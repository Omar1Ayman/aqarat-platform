from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from core.embeds import validate_map_embed_url, validate_tour_embed_url
from core.validators import validate_image_file


class District(models.Model):
    name = models.CharField("اسم الحي", max_length=120)
    name_en = models.CharField("District name (EN)", max_length=120, blank=True, default="")
    slug = models.SlugField("المعرّف (إنجليزي)", unique=True)
    city = models.CharField("المدينة", max_length=120, default="جدة")
    city_en = models.CharField("City (EN)", max_length=120, blank=True, default="")

    class Meta:
        verbose_name = "حي"
        verbose_name_plural = "الأحياء"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} - {self.city}"


def public_project_q(prefix=""):
    """شرط «مشروع ظاهر للزوار» لأي استعلام: منشور وترخيصه غير منتهٍ.
    مثال: Unit.objects.filter(public_project_q("project__"))"""
    from django.utils import timezone

    return (Q(**{f"{prefix}is_published": True})
            & ~Q(**{f"{prefix}licence_expiry__lt": timezone.localdate()}))


class PublicProjectManager(models.Manager):
    """المشاريع الظاهرة للزوار: منشورة وترخيصها الإعلاني ساري.

    لائحة التسويق والإعلانات العقارية تلزم بإزالة الإعلان عند انتهاء
    الترخيص، لذلك يُخفى المشروع تلقائياً بعد تاريخ انتهاء ترخيصه دون
    تدخل يدوي. المشاريع بلا تاريخ انتهاء مسجّل تظهر ما دامت منشورة.
    """

    def get_queryset(self):
        from django.utils import timezone

        return (
            super().get_queryset()
            .filter(is_published=True)
            .exclude(licence_expiry__lt=timezone.localdate())
        )


class Project(models.Model):
    class Status(models.TextChoices):
        OFF_PLAN = "off_plan", _("على الخارطة")
        UNDER_CONSTRUCTION = "under_construction", _("تحت الإنشاء")
        READY = "ready", _("جاهز")

    name = models.CharField("اسم المشروع", max_length=160)
    name_en = models.CharField("Project name (EN)", max_length=160, blank=True, default="")
    slug = models.SlugField("المعرّف (إنجليزي)", unique=True)
    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name="projects", verbose_name="الحي")
    status = models.CharField("الحالة", max_length=20, choices=Status.choices, default=Status.UNDER_CONSTRUCTION)
    completion_percent = models.PositiveSmallIntegerField("نسبة الإنجاز %", default=0)
    starting_price = models.PositiveIntegerField("الأسعار تبدأ من (ر.س)", null=True, blank=True)
    description = models.TextField("الوصف", blank=True)
    description_en = models.TextField("Description (EN)", blank=True, default="")
    map_embed_url = models.URLField("رابط خريطة Google (embed)", blank=True,
                                    validators=[validate_map_embed_url])
    latitude = models.DecimalField("خط العرض", max_digits=9, decimal_places=6, null=True, blank=True,
                                   help_text="للخريطة التفاعلية، مثال: 21.543333")
    longitude = models.DecimalField("خط الطول", max_digits=9, decimal_places=6, null=True, blank=True,
                                    help_text="للخريطة التفاعلية، مثال: 39.172778")
    rega_licence = models.CharField("رقم ترخيص REGA للمشروع", max_length=60, blank=True,
                                    help_text="يُعرض فقط عند تعبئته - لا يُخترع أبداً")
    wafi_licence = models.CharField("رقم ترخيص وافي للمشروع", max_length=60, blank=True)
    licence_expiry = models.DateField(
        "تاريخ انتهاء ترخيص التسويق/الإعلان", null=True, blank=True,
        help_text="يُخفى المشروع تلقائياً عن الزوار بعد هذا التاريخ (لائحة الإعلانات العقارية)")
    cover = models.ImageField("الصورة الرئيسية", upload_to="projects/", blank=True, null=True,
                              validators=[validate_image_file])
    is_featured = models.BooleanField("مميز في الرئيسية", default=False)
    is_published = models.BooleanField("منشور", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager()       # كل السجلات (أدمن ولوحة تحكم)
    public = PublicProjectManager()  # المنشور وساري الترخيص فقط

    def clean(self):
        super().clean()
        if self.is_published and not (self.rega_licence or self.wafi_licence):
            raise ValidationError({
                "is_published": "لا يمكن نشر المشروع بلا رقم ترخيص: أدخل رقم ترخيص "
                                "REGA أو وافي أولاً، أو ألغِ النشر. (لائحة التسويق "
                                "والإعلانات العقارية تلزم بإظهار رقم الترخيص)"
            })

    @property
    def licence_expired(self):
        from django.utils import timezone
        return self.licence_expiry is not None and self.licence_expiry < timezone.localdate()

    class Meta:
        verbose_name = "مشروع"
        verbose_name_plural = "المشاريع"
        ordering = ["-is_featured", "-created_at"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("properties:detail", args=[self.slug])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["cover"])

    def available_units(self):
        return self.units.filter(status=Unit.Status.AVAILABLE)


class Building(models.Model):
    """مبنى داخل مشروع: المشروع ← مبنى ← دور ← وحدة."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="buildings", verbose_name="المشروع")
    name = models.CharField("اسم/رقم المبنى", max_length=60)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)

    class Meta:
        verbose_name = "مبنى"
        verbose_name_plural = "المباني"
        ordering = ["order", "name"]
        unique_together = [("project", "name")]

    def __str__(self):
        return f"{self.project.name} - {self.name}"


class Floor(models.Model):
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="floors", verbose_name="المبنى")
    label = models.CharField("الدور", max_length=40, help_text="مثال: الأرضي، 1، 2")
    order = models.PositiveSmallIntegerField("الترتيب", default=0)

    class Meta:
        verbose_name = "دور"
        verbose_name_plural = "الأدوار"
        ordering = ["order", "label"]
        unique_together = [("building", "label")]

    def __str__(self):
        return f"{self.building} - دور {self.label}"


class Unit(models.Model):
    class Type(models.TextChoices):
        APARTMENT = "apartment", _("شقة")
        VILLA = "villa", _("فيلا")
        DUPLEX = "duplex", _("دوبلكس")
        PENTHOUSE = "penthouse", _("بنتهاوس")
        STUDIO = "studio", _("استوديو")

    class Status(models.TextChoices):
        AVAILABLE = "available", _("متاحة")
        RESERVED = "reserved", _("محجوزة")
        SOLD = "sold", _("مباعة")

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="units", verbose_name="المشروع")
    unit_number = models.CharField("رقم الوحدة", max_length=30)
    unit_type = models.CharField("النوع", max_length=20, choices=Type.choices, default=Type.APARTMENT)
    bedrooms = models.PositiveSmallIntegerField("غرف النوم", default=3)
    bathrooms = models.PositiveSmallIntegerField("دورات المياه", default=2)
    area_sqm = models.PositiveIntegerField("المساحة (م²)")
    price = models.PositiveIntegerField("السعر (ر.س)")
    floor = models.ForeignKey(Floor, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="units", verbose_name="الدور")
    status = models.CharField("الحالة", max_length=12, choices=Status.choices, default=Status.AVAILABLE)
    finish_choice = models.BooleanField("اختيار التشطيبات متاح", default=False,
                                        help_text="يتيح للمشتري اختيار الدهانات والديكورات")
    description = models.TextField("ملاحظات", blank=True)
    listed_at = models.DateTimeField("آخر ظهور كمتاحة", null=True, blank=True, db_index=True,
                                     help_text="يُسجَّل عند إضافة الوحدة أو عودتها متاحة؛ تُبنى عليه تنبيهات الوحدات المناسبة.")

    class Meta:
        verbose_name = "وحدة"
        verbose_name_plural = "الوحدات"
        ordering = ["project", "unit_number"]
        unique_together = [("project", "unit_number")]

    def __str__(self):
        return f"{self.project.name} - {self.unit_number}"

    def save(self, *args, **kwargs):
        if self.listed_at is None and self.pk is None:
            from django.utils import timezone as _tz
            self.listed_at = _tz.now()
        super().save(*args, **kwargs)

    @property
    def cover_image(self):
        """أول صورة للوحدة (من الذاكرة لو جُلبت مسبقاً بـ prefetch)، أو None."""
        imgs = list(self.images.all())
        return imgs[0] if imgs else None

    @property
    def price_per_sqm(self):
        """سعر المتر المربع (ر.س) مقرّباً لأقرب ريال؛ None لو المساحة صفر."""
        if not self.area_sqm:
            return None
        return round(self.price / self.area_sqm)

    def alternatives(self):
        """وحدات متاحة بديلة: نفس المشروع والنوع أو عدد الغرف نفسه."""
        return (
            Unit.objects.filter(project=self.project, status=Unit.Status.AVAILABLE)
            .filter(models.Q(unit_type=self.unit_type) | models.Q(bedrooms=self.bedrooms))
            .exclude(pk=self.pk).select_related("project", "project__district")[:4]
        )


class ProjectImage(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="images", verbose_name="المشروع")
    image = models.ImageField("الصورة", upload_to="projects/gallery/", validators=[validate_image_file])
    caption = models.CharField("التعليق", max_length=160, blank=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)

    class Meta:
        verbose_name = "صورة مشروع"
        verbose_name_plural = "معرض الصور"
        ordering = ["order"]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["image"])


class FloorPlan(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="floor_plans", verbose_name="المشروع")
    title = models.CharField("العنوان", max_length=120)
    image = models.ImageField("المخطط", upload_to="projects/plans/", validators=[validate_image_file])

    class Meta:
        verbose_name = "مخطط"
        verbose_name_plural = "المخططات"

    def __str__(self):
        return f"{self.project.name} - {self.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["image"])


class UnitImage(models.Model):
    """صورة لوحدة بعينها. الأولى بالترتيب هي صورة البطاقة؛ لو لا توجد صور يظهر بديل أنيق."""

    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="images", verbose_name="الوحدة")
    image = models.ImageField("الصورة", upload_to="units/", validators=[validate_image_file])
    caption = models.CharField("التعليق", max_length=160, blank=True)
    order = models.PositiveSmallIntegerField("الترتيب (الأصغر أولاً)", default=0)

    class Meta:
        verbose_name = "صورة وحدة"
        verbose_name_plural = "صور الوحدة"
        ordering = ["order", "pk"]

    def __str__(self):
        return f"{self.unit} #{self.order}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["image"])


class UnitStatusHistory(models.Model):
    """سجل كل تغيير في حالة الوحدة."""

    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="status_history", verbose_name="الوحدة")
    old_status = models.CharField("من", max_length=12, blank=True)
    new_status = models.CharField("إلى", max_length=12)
    changed_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True,
                                   verbose_name="بواسطة")
    reason = models.CharField("السبب", max_length=300, blank=True)
    created_at = models.DateTimeField("الوقت", auto_now_add=True)

    class Meta:
        verbose_name = "تغيير حالة وحدة"
        verbose_name_plural = "سجل حالات الوحدات"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.unit}: {self.old_status} -> {self.new_status}"


class MediaTour(models.Model):
    """جولة افتراضية 360 أو فيديو لمشروع أو وحدة.

    رابط التضمين يُتحقق منه مقابل قائمة بيضاء (core/embeds.py) قبل الحفظ.
    """

    class Kind(models.TextChoices):
        TOUR_360 = "tour360", "جولة 360"
        VIDEO = "video", "فيديو"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tours",
                                verbose_name="المشروع", null=True, blank=True)
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="tours",
                             verbose_name="الوحدة", null=True, blank=True)
    kind = models.CharField("النوع", max_length=10, choices=Kind.choices, default=Kind.TOUR_360)
    title = models.CharField("العنوان", max_length=160)
    title_en = models.CharField("Title (EN)", max_length=160, blank=True, default="")
    embed_url = models.URLField("رابط التضمين (https)", validators=[validate_tour_embed_url],
                                help_text="YouTube أو Vimeo أو Matterport أو Kuula فقط")
    order = models.PositiveSmallIntegerField("الترتيب", default=0)
    is_published = models.BooleanField("منشور", default=True)

    class Meta:
        verbose_name = "جولة / فيديو"
        verbose_name_plural = "الجولات والفيديوهات"
        ordering = ["order", "id"]

    def clean(self):
        super().clean()
        if self.embed_url:
            validate_tour_embed_url(self.embed_url)
        if self.unit_id and self.project_id and self.unit.project_id != self.project_id:
            raise ValidationError("الوحدة المختارة لا تتبع المشروع المحدد.")
        if not self.unit_id and not self.project_id:
            raise ValidationError("اربط الجولة بمشروع أو بوحدة على الأقل.")

    def __str__(self):
        return f"{self.title} ({self.get_kind_display()})"


class NearbyPlace(models.Model):
    """مكان قريب من المشروع يظهر على الخريطة التفاعلية (إحداثيات يدخلها الأدمن)."""

    class Category(models.TextChoices):
        MOSQUE = "mosque", "مسجد"
        SCHOOL = "school", "مدرسة"
        MALL = "mall", "مركز تجاري"
        HOSPITAL = "hospital", "مستشفى"
        PARK = "park", "حديقة"
        TRANSIT = "transit", "مواصلات"
        OTHER = "other", "أخرى"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="nearby_places",
                                verbose_name="المشروع")
    name = models.CharField("الاسم", max_length=160)
    name_en = models.CharField("Name (EN)", max_length=160, blank=True, default="")
    category = models.CharField("التصنيف", max_length=12, choices=Category.choices, default=Category.OTHER)
    latitude = models.DecimalField("خط العرض", max_digits=9, decimal_places=6)
    longitude = models.DecimalField("خط الطول", max_digits=9, decimal_places=6)

    class Meta:
        verbose_name = "مكان قريب"
        verbose_name_plural = "الأماكن القريبة"
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"


class PaymentPlan(models.Model):
    """خطة دفع يضبطها الأدمن لكل مشروع (أو عامة لكل المشاريع)."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="payment_plans",
        verbose_name="المشروع", null=True, blank=True,
        help_text="اتركه فارغاً لتُطبق الخطة على كل المشاريع",
    )
    name = models.CharField("اسم الخطة", max_length=120)
    name_en = models.CharField("Plan name (EN)", max_length=120, blank=True, default="")
    down_payment_percent = models.DecimalField("الدفعة الأولى %", max_digits=5, decimal_places=2)
    months = models.PositiveIntegerField("عدد الأقساط الشهرية")
    notes = models.CharField("ملاحظات", max_length=300, blank=True)
    notes_en = models.CharField("Notes (EN)", max_length=300, blank=True, default="")
    is_active = models.BooleanField("نشطة", default=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)

    class Meta:
        verbose_name = "خطة دفع"
        verbose_name_plural = "خطط الدفع"
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.name} ({self.down_payment_percent}% / {self.months} قسط)"

    def breakdown(self, price):
        from .calc import payment_plan_breakdown

        return payment_plan_breakdown(price, self.down_payment_percent, self.months)
