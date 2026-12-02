from decimal import Decimal, InvalidOperation

from django.db.models import Avg, Count, ExpressionWrapper, F, FloatField, Max, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from crm.forms import BookingForm
from .models import District, Project, Unit, public_project_q


def with_unit_stats(qs):
    """إحصاءات الوحدات لكل مشروع بجلبة واحدة (بدل استعلامين لكل بطاقة)."""
    return qs.annotate(
        avail_count=Count("units", filter=Q(units__status=Unit.Status.AVAILABLE)),
        total_count=Count("units"),
        min_area=Min("units__area_sqm"), max_area=Max("units__area_sqm"),
        min_beds=Min("units__bedrooms"), max_beds=Max("units__bedrooms"),
        avg_ppm=Avg(
            ExpressionWrapper(F("units__price") * 1.0 / F("units__area_sqm"), output_field=FloatField()),
            filter=Q(units__status=Unit.Status.AVAILABLE, units__area_sqm__gt=0),
        ),
    )


def project_list(request):
    projects = with_unit_stats(Project.public.select_related("district"))
    district = request.GET.get("district")
    status = request.GET.get("status")
    if district:
        projects = projects.filter(district__slug=district)
    if status:
        projects = projects.filter(status=status)
    return render(
        request,
        "properties/list.html",
        {
            "projects": projects,
            "districts": District.objects.all(),
            "statuses": Project.Status.choices,
            "selected_district": district,
            "selected_status": status,
            "filtered": bool(district or status),
        },
    )


def _unit_initial(request, units):
    """يحدد الوحدة مسبقاً في نموذج الحجز لو جاء الزائر من زر «احجز» على بطاقة وحدة (?unit=ID)."""
    raw = request.GET.get("unit", "")
    if raw.isdigit() and any(u.pk == int(raw) and u.status == Unit.Status.AVAILABLE for u in units):
        return {"unit": int(raw)}
    return {}


def project_detail(request, slug):
    project = get_object_or_404(Project.public.select_related("district"), slug=slug)
    # كل الوحدات بجلبة واحدة مع المبنى والدور، والبدائل تُحسب في الذاكرة.
    units = list(project.units.select_related("floor", "floor__building").prefetch_related("images").all())
    for u in units:
        u.project = project  # نفس الكائن، بدل جلبه من القاعدة لكل وحدة
    available = [u for u in units if u.status == Unit.Status.AVAILABLE]
    available_count = len(available)
    facts = {
        "total": len(units),
        "min_area": min((u.area_sqm for u in units), default=None),
        "max_area": max((u.area_sqm for u in units), default=None),
        "min_beds": min((u.bedrooms for u in units), default=None),
        "max_beds": max((u.bedrooms for u in units), default=None),
        "bed_options": sorted({u.bedrooms for u in units}),
        "avg_ppm": (round(sum(u.price for u in available) / sum(u.area_sqm for u in available))
                    if available and sum(u.area_sqm for u in available) else None),
        "min_price": min((u.price for u in available), default=None),
        "max_price": max((u.price for u in available), default=None),
    }
    for unit in units:
        unit.alternatives_list = [
            a for a in available
            if a.pk != unit.pk
            and (a.unit_type == unit.unit_type or a.bedrooms == unit.bedrooms)
        ][:4]

    ld_items = [{
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "الرئيسية", "item": request.build_absolute_uri("/")},
            {"@type": "ListItem", "position": 2, "name": "المشاريع",
             "item": request.build_absolute_uri("/projects/")},
            {"@type": "ListItem", "position": 3, "name": project.name},
        ],
    }]
    listing = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": project.name,
        "category": "Real Estate",
        "areaServed": {"@type": "City", "name": project.district.city},
    }
    if project.starting_price:
        listing["offers"] = {
            "@type": "AggregateOffer",
            "priceCurrency": "SAR",
            "lowPrice": project.starting_price,
            "offerCount": available_count,
            "availability": ("https://schema.org/InStock" if available_count
                             else "https://schema.org/OutOfStock"),
        }
    ld_items.append(listing)

    from .models import MediaTour, PaymentPlan

    plans = list(project.payment_plans.filter(is_active=True))
    if not plans:
        plans = list(PaymentPlan.objects.filter(is_active=True, project__isnull=True))

    tours = list(
        MediaTour.objects.filter(is_published=True)
        .filter(Q(project=project) | Q(unit__project=project))
        .select_related("unit")
    )
    from core.i18n_fields import tf

    nearby = [
        {"name": tf(place, "name"), "category": place.get_category_display(),
         "lat": float(place.latitude), "lon": float(place.longitude)}
        for place in project.nearby_places.all()
    ]

    return render(
        request,
        "properties/detail.html",
        {
            "project": project,
            "units": units,
            "available_count": available_count,
            "facts": facts,
            "booking_form": BookingForm(project=project, initial=_unit_initial(request, units)),
            "payment_plans": plans,
            "tours": tours,
            "nearby_places": nearby,
            "has_map": project.latitude is not None and project.longitude is not None,
            "ld": jsonld_script(ld_items) if len(ld_items) > 1 else jsonld_script(ld_items[0]),
        },
    )


def unit_quote(request, pk):
    """عرض سعر فوري PDF: نموذج بسيط ثم توليد الملف وإنشاء lead."""
    from django.contrib import messages
    from django.http import HttpResponse
    from django.utils import timezone

    from core.models import SiteSettings
    from core.security import honeypot_valid, rate_limit
    from crm.models import Lead
    from crm.services import process_new_lead
    from .forms import QuoteRequestForm
    from .quote import build_quote_pdf

    unit = get_object_or_404(
        Unit.objects.filter(public_project_q("project__")).select_related("project", "project__district"),
        pk=pk, status=Unit.Status.AVAILABLE,
    )

    @rate_limit("quote", limit=10, period=3600)
    def _post(req):
        if not honeypot_valid(req):
            return redirect("core:thanks")
        form = QuoteRequestForm(req.POST, project=unit.project)
        if not form.is_valid():
            return render(req, "properties/quote_form.html",
                          {"unit": unit, "form": form}, status=422)
        plan = form.cleaned_data["plan"]
        from core.attribution import apply_attribution
        lead = Lead.objects.create(
            name=form.cleaned_data["name"],
            phone=form.cleaned_data["phone"],
            source=Lead.Source.QUOTE,
            project=unit.project,
            unit=unit,
            message=f"طلب عرض سعر PDF للوحدة {unit.unit_number} - خطة: {plan.name}",
            consent_at=timezone.now() if form.cleaned_data.get("consent") else None,
        )
        apply_attribution(lead, req)
        lead.save()
        process_new_lead(lead)
        site = SiteSettings.load()
        pdf = build_quote_pdf(site, unit, plan, lead.name, lead.phone,
                              quote_ref=f"Q-{lead.pk:06d}")
        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="quote-{unit.project.slug}-{unit.unit_number}.pdf"')
        return response

    if request.method == "POST":
        return _post(request)
    form = QuoteRequestForm(project=unit.project)
    return render(request, "properties/quote_form.html", {"unit": unit, "form": form})


def unit_finder(request):
    units = Unit.objects.filter(public_project_q("project__")).select_related("project", "project__district")

    district = request.GET.get("district")
    unit_type = request.GET.get("unit_type")
    status = request.GET.get("status")
    min_area = request.GET.get("min_area")
    max_price = request.GET.get("max_price")
    bedrooms = request.GET.get("bedrooms")
    q = request.GET.get("q")

    if district:
        units = units.filter(project__district__slug=district)
    if unit_type:
        units = units.filter(unit_type=unit_type)
    if status:
        units = units.filter(status=status)
    if min_area and min_area.isdigit():
        units = units.filter(area_sqm__gte=int(min_area))
    if max_price and max_price.isdigit():
        units = units.filter(price__lte=int(max_price))
    if bedrooms and bedrooms.isdigit():
        units = units.filter(bedrooms=int(bedrooms))
    if q:
        units = units.filter(Q(project__name__icontains=q) | Q(unit_number__icontains=q))

    return render(
        request,
        "properties/finder.html",
        {
            "units": units[:200],
            "total": units.count(),
            "districts": District.objects.all(),
            "types": Unit.Type.choices,
            "statuses": Unit.Status.choices,
        },
    )


from core.i18n_fields import tf
from core.security import rate_limit
from core.views import jsonld_script
from .calc import (affordable_principal, amortization_schedule,
                   mortgage_monthly_payment, rent_vs_own)
from .models import PaymentPlan
from .services import rank_units


def smart_finder(request):
    """محرك البحث الذكي: قواعد واضحة، وحدات متاحة فقط، وسبب لكل نتيجة."""
    from crm.forms import FinderInquiryForm

    g = request.GET
    criteria = {}
    if g.get("budget_max", "").isdigit():
        criteria["budget_max"] = int(g["budget_max"])
    if g.get("district"):
        criteria["district"] = g["district"]
    if g.get("unit_type"):
        criteria["unit_type"] = g["unit_type"]
    if g.get("bedrooms", "").isdigit():
        criteria["bedrooms"] = int(g["bedrooms"])
    if g.get("min_area", "").isdigit():
        criteria["min_area"] = int(g["min_area"])
    if g.get("delivery"):
        criteria["delivery"] = g["delivery"]

    searched = bool(criteria)
    results = rank_units(criteria) if searched else []
    perfect = [row for row in results if row[1] == row[2]]
    near = [row for row in results if row[1] != row[2]]
    inquiry_form = None
    if searched and not perfect:
        labels = {
            "budget_max": lambda v: f"ميزانية حتى {v:,} ر.س",
            "district": lambda v: f"الحي: {District.objects.filter(slug=v).values_list('name', flat=True).first() or v}",
            "unit_type": lambda v: f"النوع: {dict(Unit.Type.choices).get(v, v)}",
            "bedrooms": lambda v: f"{v} غرف",
            "min_area": lambda v: f"مساحة {v} م² فأكثر",
            "delivery": lambda v: f"التسليم: {dict(Project.Status.choices).get(v, v)}",
        }
        summary = "، ".join(labels[k](v) for k, v in criteria.items() if k in labels)
        inquiry_form = FinderInquiryForm(initial={
            "budget_max": criteria.get("budget_max"),
            "message": f"معايير بحثي: {summary}",
        })
    return render(request, "properties/smart_finder.html", {
        "searched": searched,
        "perfect": perfect,
        "near": near,
        "inquiry_form": inquiry_form,
        "districts": District.objects.all(),
        "types": Unit.Type.choices,
        "deliveries": Project.Status.choices,
    })


def finder_inquiry(request):
    """يستقبل نموذج «سجّل اهتمامك» من محرك البحث."""
    from crm.forms import FinderInquiryForm

    if request.method == "POST":
        from core.security import honeypot_valid
        if not honeypot_valid(request):
            return redirect("core:thanks")
        form = FinderInquiryForm(request.POST)
        if form.is_valid():
            form.save(request)
            from django.contrib import messages as flash
            flash.success(request, "سجّلنا اهتمامك، وسيتواصل معك فريق المبيعات عند توفر ما يناسبك.")
            return redirect("core:thanks")
    return redirect("finder")


def compare(request):
    """مقارنة جنباً إلى جنب بين مشروعين أو ثلاثة (بيانات حقيقية من القاعدة)."""
    from django.db.models import Count, Max, Min

    slugs = [s for s in request.GET.getlist("p") if s][:3]
    projects = list(
        Project.public.filter(slug__in=slugs)
        .select_related("district")
        .annotate(
            available_count=Count("units", filter=Q(units__status=Unit.Status.AVAILABLE)),
            min_price=Min("units__price"),
            max_price=Max("units__price"),
            min_area=Min("units__area_sqm"),
            max_area=Max("units__area_sqm"),
        )
    )
    projects.sort(key=lambda p: slugs.index(p.slug) if p.slug in slugs else 99)
    for p in projects:
        p.plan_list = (list(p.payment_plans.filter(is_active=True))
                       or list(PaymentPlan.objects.filter(is_active=True, project__isnull=True)))
    return render(request, "properties/compare.html", {
        "all_projects": Project.public.select_related("district"),
        "projects": projects,
        "selected": slugs,
    })


# حدود مدخلات الحاسبات: أرقام واقعية للسوق، وتحمي الـ worker من طلبات ضخمة.
CALC_MAX_PRICE = Decimal("1000000000")   # مليار ريال
CALC_MAX_YEARS = Decimal("50")
CALC_MAX_SCHEDULE_MONTHS = 600           # جدول السداد: 50 سنة كحد أقصى


def _calc_decimal(g, key, minimum, maximum):
    """يقرأ رقماً عشرياً من GET بأمان: يقبل الكسور، ويرفض اللارقم والخارج
    عن الحد بإرجاع None بدل أي استثناء (لا 500 أبداً من مدخلات الزائر)."""
    raw = (g.get(key) or "").strip().replace(",", "")
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    if not value.is_finite() or value < minimum or value > maximum:
        return None
    return value


def calculators(request):
    """حاسبات استرشادية: خطة الدفع، القسط التمويلي، والاستطاعة.

    كل المدخلات من المستخدم أو من خطط الدفع المضبوطة من الأدمن، مع إخلاء مسؤولية واضح.
    """
    g = request.GET
    plan_result = None
    plan_price = None
    selected_plan = None
    plans = PaymentPlan.objects.filter(is_active=True).select_related("project")
    plan_price_dec = _calc_decimal(g, "plan_price", Decimal("1"), CALC_MAX_PRICE)
    if g.get("plan", "").isdigit() and plan_price_dec is not None:
        selected_plan = plans.filter(pk=int(g["plan"])).first()
        plan_price = plan_price_dec
        if selected_plan:
            plan_result = selected_plan.breakdown(plan_price_dec)

    mortgage_result = None
    mortgage_inputs = None
    m_price = _calc_decimal(g, "m_price", Decimal("1"), CALC_MAX_PRICE)
    m_down = _calc_decimal(g, "m_down", Decimal("0"), Decimal("100"))
    m_rate = _calc_decimal(g, "m_rate", Decimal("0"), Decimal("50"))
    m_years = _calc_decimal(g, "m_years", Decimal("0.1"), CALC_MAX_YEARS)
    if None not in (m_price, m_down, m_rate, m_years):
        mortgage_inputs = {"price": m_price, "down": m_down, "rate": m_rate, "years": m_years}
        down = (m_price * m_down / 100).quantize(Decimal("1"))
        loan = m_price - down
        monthly = mortgage_monthly_payment(loan, m_rate, m_years)
        months = int(m_years * 12)
        mortgage_result = {
            "loan": loan,
            "down": down,
            "monthly": monthly,
            "months": months,
            "total": monthly * months,
            "profit": monthly * months - loan,
        }

    afford_result = None
    a_monthly = _calc_decimal(g, "a_monthly", Decimal("1"), CALC_MAX_PRICE)
    a_rate = _calc_decimal(g, "a_rate", Decimal("0"), Decimal("50"))
    a_years = _calc_decimal(g, "a_years", Decimal("0.1"), CALC_MAX_YEARS)
    if None not in (a_monthly, a_rate, a_years):
        max_loan = affordable_principal(a_monthly, a_rate, a_years)
        down_percent = _calc_decimal(g, "a_down", Decimal("0"), Decimal("99")) or Decimal("0")
        max_price = max_loan
        if down_percent > 0:
            max_price = (max_loan / (1 - down_percent / 100)).quantize(max_loan)
        afford_result = {"max_loan": max_loan, "max_price": max_price, "down_percent": down_percent}

    rvo_result = None
    r_rent = _calc_decimal(g, "r_rent", Decimal("0"), CALC_MAX_PRICE)
    r_price = _calc_decimal(g, "r_price", Decimal("0"), CALC_MAX_PRICE)
    r_down = _calc_decimal(g, "r_down", Decimal("0"), Decimal("100"))
    r_rate = _calc_decimal(g, "r_rate", Decimal("0"), Decimal("50"))
    r_years = _calc_decimal(g, "r_years", Decimal("0.1"), CALC_MAX_YEARS)
    if None not in (r_rent, r_price, r_down, r_rate, r_years):
        if r_rent > 0 and r_price > 0:
            rvo_result = rent_vs_own(r_rent, r_price, r_down, r_rate, r_years)

    schedule_rows = None
    if mortgage_result and g.get("schedule") == "1":
        # جدول السداد محدود الطول: النمو خطي في عدد الشهور، وبلا سقف كان
        # طلب واحد (مثلاً 2000 سنة) ينتج 24 ألف صف ويشغل الـ worker.
        if mortgage_result["months"] <= CALC_MAX_SCHEDULE_MONTHS:
            schedule_rows = amortization_schedule(
                mortgage_inputs["price"] - mortgage_result["down"],
                mortgage_inputs["rate"], mortgage_inputs["years"])

    return render(request, "properties/calculators.html", {
        "plans": plans,
        "plan_result": plan_result,
        "plan_price": plan_price,
        "selected_plan": selected_plan,
        "mortgage_result": mortgage_result,
        "afford_result": afford_result,
        "rvo_result": rvo_result,
        "schedule_rows": schedule_rows,
    })


def favorites_page(request):
    """صفحة مفضلة الزائر: تُملأ من متصفحه (localStorage) عبر favorites_api."""
    return render(request, "properties/favorites.html")


@rate_limit("favorites_api", limit=120, period=3600)
def favorites_api(request):
    """يعيد بيانات عامة فقط (منشورة) للمشاريع والوحدات المطلوبة.

    لا توجد هنا أي بيانات زائر أو عميل: المعرفات تأتي من متصفح الزائر نفسه
    والرد لا يتضمن إلا ما هو ظاهر أصلاً على صفحات الموقع العامة.
    """
    from django.http import JsonResponse

    slugs = [s for s in request.GET.get("projects", "").split(",") if s][:50]
    unit_ids = [int(u) for u in request.GET.get("units", "").split(",") if u.isdigit()][:50]
    projects = (Project.public.filter(slug__in=slugs)
                .select_related("district"))
    units = (Unit.objects.filter(public_project_q("project__"), pk__in=unit_ids)
             .select_related("project", "project__district"))
    return JsonResponse({
        "projects": [{
            "slug": p.slug,
            "name": tf(p, "name"),
            "url": p.get_absolute_url(),
            "district": tf(p.district, "name"),
            "city": tf(p.district, "city"),
            "status": p.get_status_display(),
            "status_code": p.status,
            "starting_price": p.starting_price,
            "cover": p.cover.url if p.cover else "",
        } for p in projects],
        "units": [{
            "id": u.pk,
            "unit_number": u.unit_number,
            "type": u.get_unit_type_display(),
            "bedrooms": u.bedrooms,
            "area_sqm": u.area_sqm,
            "price": u.price,
            "status": u.get_status_display(),
            "status_code": u.status,
            "project_name": tf(u.project, "name"),
            "project_url": u.project.get_absolute_url(),
        } for u in units],
    })


def projects_map(request):
    """كل المشاريع المنشورة ذات الإحداثيات على خريطة واحدة."""
    projects = (Project.public.filter(
                                       latitude__isnull=False,
                                       longitude__isnull=False)
                .select_related("district"))
    markers = [{
        "name": tf(p, "name"),
        "url": p.get_absolute_url(),
        "lat": float(p.latitude),
        "lon": float(p.longitude),
        "district": tf(p.district, "name"),
        "status": p.get_status_display(),
        "starting_price": p.starting_price,
    } for p in projects]
    return render(request, "properties/map.html", {
        "markers": markers,
        "mapped_count": len(markers),
        "total_count": Project.public.count(),
    })


def unit_detail(request, pk):
    """صفحة وحدة مستقلة: مواصفات واضحة، السعر وسعر المتر، وخطوات مباشرة (حجز/عرض سعر/واتساب)."""
    unit = get_object_or_404(
        Unit.objects.filter(public_project_q("project__")).select_related(
            "project", "project__district", "floor", "floor__building").prefetch_related("images"),
        pk=pk,
    )
    project = unit.project
    available = unit.status == Unit.Status.AVAILABLE
    from .models import PaymentPlan

    plans = list(project.payment_plans.filter(is_active=True))
    if not plans:
        plans = list(PaymentPlan.objects.filter(is_active=True, project__isnull=True))
    monthly = None
    if plans and available:
        plan = plans[0]
        if plan.months:
            monthly = round(unit.price * (100 - plan.down_payment_percent) / 100 / plan.months)
        else:
            plan = None
    else:
        plan = None
    return render(request, "properties/unit_detail.html", {
        "unit": unit, "project": project, "available": available, "plan": plan, "monthly": monthly,
        "alternatives": list(unit.alternatives().prefetch_related("images")),
        "booking_form": BookingForm(project=project, initial={"unit": unit.pk} if available else {}),
    })


def project_brochure(request, slug):
    """كتيّب المشروع PDF (بيانات عامة فقط، لمشروع منشور وترخيصه ساري)."""
    from django.http import HttpResponse

    from core.models import SiteSettings
    from core.security import rate_limit
    from .brochure import build_brochure_pdf

    @rate_limit("brochure", limit=30, period=3600)
    def _get(req):
        project = get_object_or_404(Project.public.select_related("district"), slug=slug)
        units = list(project.units.order_by("price"))
        pdf = build_brochure_pdf(SiteSettings.load(), project, units)
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{project.slug}-brochure.pdf"'
        return resp
    return _get(request)


def search_api(request):
    """بحث سريع (JSON) للمشاريع والوحدات المتاحة. للعامة، بيانات منشورة فقط."""
    from django.http import JsonResponse
    from django.db.models import Q

    from core.security import rate_limit

    @rate_limit("search", limit=120, period=600)
    def _get(req):
        q = (req.GET.get("q") or "").strip()[:60]
        if len(q) < 2:
            return JsonResponse({"projects": [], "units": []})
        projects = (Project.public.select_related("district")
                    .filter(Q(name__icontains=q) | Q(name_en__icontains=q) | Q(district__name__icontains=q))[:5])
        units = (Unit.objects.filter(public_project_q("project__"), status=Unit.Status.AVAILABLE)
                 .filter(Q(unit_number__icontains=q) | Q(project__name__icontains=q))
                 .select_related("project")[:5])
        return JsonResponse({
            "projects": [{"name": p.name, "sub": p.district.name, "url": p.get_absolute_url(),
                          "price": p.starting_price} for p in projects],
            "units": [{"name": f"{u.unit_number}", "sub": u.project.name, "url": reverse("unit_detail", args=[u.pk]),
                       "price": u.price} for u in units],
        })
    return _get(request)
