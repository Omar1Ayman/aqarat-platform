from django.db import models
from core.validators import validate_image_file


class Publishable(models.Model):
    is_published = models.BooleanField("منشور", default=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)

    class Meta:
        abstract = True
        ordering = ["order", "id"]


class Page(Publishable):
    title = models.CharField("العنوان", max_length=200)
    title_en = models.CharField("Title (EN)", max_length=200, blank=True, default="")
    slug = models.SlugField("المعرّف (إنجليزي)", unique=True)
    body = models.TextField("المحتوى", help_text="وسوم أساسية فقط: p, strong, ul, li, h3, a — أي HTML آخر يُزال تلقائياً")
    body_en = models.TextField("Body (EN)", blank=True, default="")

    class Meta(Publishable.Meta):
        verbose_name = "صفحة"
        verbose_name_plural = "صفحات الموقع"

    def __str__(self):
        return self.title


class FAQ(Publishable):
    question = models.CharField("السؤال", max_length=300)
    question_en = models.CharField("Question (EN)", max_length=300, blank=True, default="")
    answer = models.TextField("الإجابة")
    answer_en = models.TextField("Answer (EN)", blank=True, default="")

    class Meta(Publishable.Meta):
        verbose_name = "سؤال شائع"
        verbose_name_plural = "الأسئلة الشائعة"

    def __str__(self):
        return self.question


class FinancingPartner(Publishable):
    name = models.CharField("اسم الجهة التمويلية", max_length=160)
    name_en = models.CharField("Name (EN)", max_length=160, blank=True, default="")
    logo = models.ImageField("الشعار", upload_to="partners/", blank=True, null=True,
                             validators=[validate_image_file])
    description = models.TextField("العرض / التفاصيل", blank=True)
    description_en = models.TextField("Details (EN)", blank=True, default="")
    url = models.URLField("الموقع", blank=True)

    class Meta(Publishable.Meta):
        verbose_name = "جهة تمويلية"
        verbose_name_plural = "الجهات التمويلية (بنوك / سكني)"

    def __str__(self):
        return self.name


class Testimonial(Publishable):
    name = models.CharField("اسم العميل", max_length=120)
    name_en = models.CharField("Client name (EN)", max_length=120, blank=True, default="")
    text = models.TextField("الرأي")
    text_en = models.TextField("Quote (EN)", blank=True, default="")

    class Meta(Publishable.Meta):
        verbose_name = "رأي عميل"
        verbose_name_plural = "آراء العملاء"

    def __str__(self):
        return self.name


class ConstructionUpdate(models.Model):
    project = models.ForeignKey("properties.Project", on_delete=models.CASCADE,
                                related_name="construction_updates", verbose_name="المشروع")
    title = models.CharField("العنوان", max_length=200)
    title_en = models.CharField("Title (EN)", max_length=200, blank=True, default="")
    body = models.TextField("التفاصيل", blank=True)
    body_en = models.TextField("Details (EN)", blank=True, default="")
    percent = models.PositiveSmallIntegerField("نسبة الإنجاز %", default=0)
    date = models.DateField("التاريخ")
    image = models.ImageField("صورة", upload_to="construction/", blank=True, null=True,
                               validators=[validate_image_file])

    class Meta:
        verbose_name = "تحديث إنشاءات"
        verbose_name_plural = "متابعة الإنشاءات"
        ordering = ["-date"]

    def __str__(self):
        return f"{self.project.name} - {self.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["image"])


class Post(models.Model):
    """مقال في المدونة / مركز المعرفة، يُدار من لوحة الأدمن."""

    title = models.CharField("العنوان", max_length=200)
    title_en = models.CharField("Title (EN)", max_length=200, blank=True, default="")
    slug = models.SlugField("المعرّف (إنجليزي)", unique=True)
    excerpt = models.CharField("المقتطف", max_length=300, blank=True)
    excerpt_en = models.CharField("Excerpt (EN)", max_length=300, blank=True, default="")
    body = models.TextField("المحتوى", help_text="وسوم أساسية فقط: p, strong, ul, li, h3, a — أي HTML آخر يُزال تلقائياً")
    body_en = models.TextField("Body (EN)", blank=True, default="")
    cover = models.ImageField("صورة الغلاف", upload_to="blog/", blank=True, null=True,
                               validators=[validate_image_file])
    meta_description = models.CharField("وصف المقال لمحركات البحث", max_length=300, blank=True)
    meta_description_en = models.CharField("Meta description (EN)", max_length=300, blank=True, default="")
    is_published = models.BooleanField("منشور", default=True)
    published_at = models.DateTimeField("تاريخ النشر", auto_now_add=True)

    class Meta:
        verbose_name = "مقال"
        verbose_name_plural = "المدونة / مركز المعرفة"
        ordering = ["-published_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["cover"])

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("cms:post_detail", args=[self.slug])


class MediaAsset(models.Model):
    """مكتبة وسائط: صور بنص بديل وحدود حجم/نوع."""

    title = models.CharField("العنوان", max_length=160)
    file = models.ImageField("الملف", upload_to="library/", validators=[validate_image_file])
    alt_text = models.CharField("النص البديل (alt)", max_length=200)
    uploaded_at = models.DateTimeField("رُفع", auto_now_add=True)

    class Meta:
        verbose_name = "ملف وسائط"
        verbose_name_plural = "مكتبة الوسائط"
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["file"])


ICON_CHOICES = [
    ("pin", "موقع"), ("palette", "تشطيبات"), ("wallet", "تمويل"), ("eye", "شفافية"),
    ("shield", "ضمان / ثقة"), ("key", "تسليم"), ("building", "مبنى"), ("award", "جائزة / جودة"),
    ("users", "عملاء"), ("clock", "التزام بالموعد"), ("leaf", "استدامة"), ("star", "تميّز"),
    ("check", "علامة صح"),
]


class Feature(Publishable):
    """ميزة في قسم «لماذا نحن»: أيقونة وعنوان ونص، ثنائية اللغة، تُدار من الأدمن."""

    icon = models.CharField("الأيقونة", max_length=12, choices=ICON_CHOICES, default="star")
    title = models.CharField("العنوان", max_length=120)
    title_en = models.CharField("Title (EN)", max_length=120, blank=True, default="")
    body = models.CharField("الوصف", max_length=300)
    body_en = models.CharField("Text (EN)", max_length=300, blank=True, default="")

    class Meta(Publishable.Meta):
        verbose_name = "ميزة (لماذا نحن)"
        verbose_name_plural = "مزايا «لماذا نحن»"

    def __str__(self):
        return self.title


class TrustStat(Publishable):
    """رقم إثبات ثقة (مثل 250+ وحدة مسلّمة). لا أرقام افتراضية: تُدخل أرقام الشركة الحقيقية فقط."""

    value = models.CharField("الرقم", max_length=20, help_text="مثال: 250+ أو 12 أو 98%")
    label = models.CharField("الوصف", max_length=80, help_text="مثال: وحدة سكنية مسلّمة")
    label_en = models.CharField("Label (EN)", max_length=80, blank=True, default="")

    class Meta(Publishable.Meta):
        verbose_name = "رقم إثبات ثقة"
        verbose_name_plural = "أرقام إثبات الثقة"

    def __str__(self):
        return f"{self.value} {self.label}"


class ProcessStep(Publishable):
    """خطوة في رحلة الشراء (من الاستفسار إلى الاستلام)."""

    title = models.CharField("العنوان", max_length=120)
    title_en = models.CharField("Title (EN)", max_length=120, blank=True, default="")
    body = models.CharField("الوصف", max_length=300, blank=True)
    body_en = models.CharField("Text (EN)", max_length=300, blank=True, default="")

    class Meta(Publishable.Meta):
        verbose_name = "خطوة في رحلة الشراء"
        verbose_name_plural = "رحلة الشراء (خطوات)"

    def __str__(self):
        return self.title


class HomeSection(models.Model):
    """قسم من أقسام الصفحة الرئيسية: يظهر/يخفى ويُرتَّب من الأدمن.

    القوالب معرّفة مسبقاً وآمنة (لا HTML حر) - الأدمن يتحكم بالعنوان والظهور والترتيب فقط.
    """

    class Key(models.TextChoices):
        HERO = "hero", "الواجهة الرئيسية"
        TRUST = "trust", "أرقام الثقة والتراخيص"
        FEATURED = "featured", "المشاريع المميزة"
        STORY = "story", "قصة المطوّر (من نحن)"
        FEATURES = "features", "لماذا نحن"
        PROCESS = "process", "رحلة الشراء"
        PARTNERS = "partners", "شركاء التمويل"
        FAQS = "faqs", "الأسئلة الشائعة"
        TESTIMONIALS = "testimonials", "آراء العملاء"
        CTA = "cta", "دعوة التواصل"

    key = models.CharField("القسم", max_length=20, choices=Key.choices, unique=True)
    title = models.CharField("عنوان بديل (اختياري)", max_length=160, blank=True,
                             help_text="يحل محل العنوان الافتراضي للقسم")
    background_image = models.ImageField(
        "صورة خلفية القسم", upload_to="home-sections/", blank=True, null=True,
        validators=[validate_image_file],
    )
    is_visible = models.BooleanField("ظاهر", default=True)
    order = models.PositiveSmallIntegerField("الترتيب", default=0)

    class Meta:
        verbose_name = "قسم رئيسية"
        verbose_name_plural = "أقسام الصفحة الرئيسية"
        ordering = ["order", "id"]

    def __str__(self):
        return self.get_key_display()

    @property
    def template_name(self):
        return f"core/sections/{self.key}.html"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.background_image:
            from core.images import optimize_instance_images
            optimize_instance_images(self, ["background_image"])


class TeamMember(Publishable):
    name = models.CharField("الاسم", max_length=120)
    name_en = models.CharField("Name (EN)", max_length=120, blank=True, default="")
    role = models.CharField("المنصب", max_length=120)
    role_en = models.CharField("Role (EN)", max_length=120, blank=True, default="")
    bio = models.CharField("نبذة قصيرة", max_length=300, blank=True, default="")
    bio_en = models.CharField("Short bio (EN)", max_length=300, blank=True, default="")
    photo = models.ImageField(
        "الصورة", upload_to="team/", blank=True, null=True,
        validators=[validate_image_file],
    )

    class Meta(Publishable.Meta):
        verbose_name = "عضو فريق"
        verbose_name_plural = "فريق العمل"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.photo:
            from core.images import optimize_instance_images
            optimize_instance_images(self, ["photo"])


class AboutPage(models.Model):
    title = models.CharField("عنوان الصفحة", max_length=160, blank=True, default="")
    title_en = models.CharField("Page title (EN)", max_length=160, blank=True, default="")
    intro = models.CharField("مقدمة مختصرة", max_length=500, blank=True, default="")
    intro_en = models.CharField("Short introduction (EN)", max_length=500, blank=True, default="")
    body = models.TextField("قصة الشركة ومحتوى الصفحة", blank=True, default="")
    body_en = models.TextField("Company story and page content (EN)", blank=True, default="")
    image = models.ImageField(
        "صورة الصفحة", upload_to="about/", blank=True, null=True,
        validators=[validate_image_file],
    )
    signature = models.CharField("الاسم والمنصب", max_length=160, blank=True, default="")
    meta_description = models.CharField("وصف الصفحة لمحركات البحث", max_length=300, blank=True, default="")
    meta_description_en = models.CharField("Page meta description (EN)", max_length=300, blank=True, default="")
    is_published = models.BooleanField("منشورة", default=True)
    updated_at = models.DateTimeField("آخر تحديث", auto_now=True)

    class Meta:
        verbose_name = "محتوى صفحة من نحن"
        verbose_name_plural = "صفحة من نحن"

    def __str__(self):
        return self.title or "من نحن"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        if self.image:
            from core.images import optimize_instance_images
            optimize_instance_images(self, ["image"])

    @classmethod
    def load(cls):
        page, _ = cls.objects.get_or_create(pk=1)
        return page
