from django.core.cache import cache
from django.core.validators import MaxValueValidator
from django.db import models
from core.validators import validate_hex_color, validate_image_file, validate_video_file


class SiteSettings(models.Model):
    """Singleton: every white-label branding field lives here.

    Rebranding the platform for another real-estate company = editing
    this record from the admin. No code changes needed.
    """

    company_name_ar = models.CharField("اسم الشركة (عربي)", max_length=120, default="شركتك العقارية")
    company_name_en = models.CharField("اسم الشركة (إنجليزي)", max_length=120, default="Your Real Estate Co.")
    tagline = models.CharField("الشعار المختصر", max_length=200, blank=True, default="")
    tagline_en = models.CharField("Tagline (EN)", max_length=200, blank=True, default="")
    logo = models.ImageField("الشعار", upload_to="branding/", blank=True, null=True,
                             validators=[validate_image_file])

    primary_color = models.CharField(
        "اللون الأساسي", max_length=7, default="#0d2440", validators=[validate_hex_color],
        help_text="لون الهوية للرأس والتنقل والأقسام الداكنة."
    )
    accent_color = models.CharField(
        "اللون المميز", max_length=7, default="#c9a24b", validators=[validate_hex_color],
        help_text="للأزرار المهمة والروابط والمؤشرات والزخارف."
    )
    light_background_color = models.CharField(
        "خلفية الصفحة", max_length=7, default="#faf7f1", validators=[validate_hex_color],
        help_text="لون المساحات خلف محتوى الموقع في المظهر الفاتح."
    )
    light_surface_color = models.CharField(
        "البطاقات والحقول", max_length=7, default="#ffffff", validators=[validate_hex_color],
        help_text="خلفية البطاقات والنماذج والمحتوى الرئيسي في المظهر الفاتح."
    )
    light_surface_alt_color = models.CharField(
        "خلفية الأقسام الثانوية", max_length=7, default="#f3eee4", validators=[validate_hex_color],
        help_text="الأقسام البديلة والأسطح الثانوية في المظهر الفاتح."
    )
    light_text_color = models.CharField(
        "النص الأساسي", max_length=7, default="#1b2430", validators=[validate_hex_color],
        help_text="العناوين والنصوص الرئيسية في المظهر الفاتح؛ يجب أن يحقق تبايناً واضحاً."
    )
    light_muted_color = models.CharField(
        "النص الثانوي", max_length=7, default="#5e6672", validators=[validate_hex_color],
        help_text="الوصف والتفاصيل الثانوية في المظهر الفاتح."
    )
    light_border_color = models.CharField(
        "الحدود والفواصل", max_length=7, default="#e7dfcf", validators=[validate_hex_color],
        help_text="حدود البطاقات والحقول والفواصل في المظهر الفاتح."
    )
    dark_background_color = models.CharField(
        "خلفية الصفحة", max_length=7, default="#070c14", validators=[validate_hex_color],
        help_text="لون المساحات خلف محتوى الموقع في المظهر الداكن."
    )
    dark_surface_color = models.CharField(
        "البطاقات والحقول", max_length=7, default="#0e1622", validators=[validate_hex_color],
        help_text="خلفية البطاقات والنماذج والمحتوى الرئيسي في المظهر الداكن."
    )
    dark_surface_alt_color = models.CharField(
        "خلفية الأقسام الثانوية", max_length=7, default="#101a29", validators=[validate_hex_color],
        help_text="الأقسام البديلة والأسطح الثانوية في المظهر الداكن."
    )
    dark_text_color = models.CharField(
        "النص الأساسي", max_length=7, default="#e8edf3", validators=[validate_hex_color],
        help_text="العناوين والنصوص الرئيسية في المظهر الداكن؛ يجب أن يحقق تبايناً واضحاً."
    )
    dark_muted_color = models.CharField(
        "النص الثانوي", max_length=7, default="#a5b0c0", validators=[validate_hex_color],
        help_text="الوصف والتفاصيل الثانوية في المظهر الداكن."
    )
    dark_border_color = models.CharField(
        "الحدود والفواصل", max_length=7, default="#22304a", validators=[validate_hex_color],
        help_text="حدود البطاقات والحقول والفواصل في المظهر الداكن."
    )

    phone = models.CharField("الرقم الموحد", max_length=20, blank=True, default="",
                             help_text="إجباري قبل النشر (يفحصه أمر preflight). لا قيمة افتراضية حتى لا يظهر رقم لا تملكه الشركة.")
    whatsapp_number = models.CharField("رقم واتساب (بصيغة دولية بدون +)", max_length=20, blank=True, default="")
    email = models.EmailField("البريد الإلكتروني", blank=True, default="")
    address = models.CharField("العنوان", max_length=250, blank=True, default="")
    address_en = models.CharField("Address (EN)", max_length=250, blank=True, default="")

    rega_licence = models.CharField("رقم ترخيص الهيئة العامة للعقار (REGA)", max_length=60, blank=True, default="")
    rega_licence_expiry = models.DateField("تاريخ انتهاء ترخيص REGA", null=True, blank=True)
    wafi_licence = models.CharField("رقم ترخيص وافي (البيع على الخارطة)", max_length=60, blank=True, default="")
    wafi_licence_expiry = models.DateField("تاريخ انتهاء ترخيص وافي", null=True, blank=True)

    instagram = models.URLField("إنستجرام", blank=True, default="")
    x_twitter = models.URLField("إكس (تويتر)", blank=True, default="")
    tiktok = models.URLField("تيك توك", blank=True, default="")
    facebook = models.URLField("فيسبوك", blank=True, default="")
    snapchat = models.URLField("سناب شات", blank=True, default="")

    viewing_slot_start = models.PositiveSmallIntegerField("بداية مواعيد المعاينة (ساعة)", default=10,
                                                          help_text="أول ساعة متاحة لحجز المعاينات، مثال: 10")
    viewing_slot_end = models.PositiveSmallIntegerField("نهاية مواعيد المعاينة (ساعة)", default=19,
                                                        help_text="آخر ساعة (غير شاملة)، مثال: 19")
    viewing_days_ahead = models.PositiveSmallIntegerField("أيام الحجز المسبق", default=7,
                                                          help_text="كم يوماً للأمام يمكن للزائر اختيار موعد")

    hero_title = models.CharField("عنوان الصفحة الرئيسية", max_length=200, default="امتلك شقتك في جدة")
    hero_title_en = models.CharField("Hero title (EN)", max_length=200, blank=True, default="")
    hero_subtitle = models.CharField("النص التمهيدي", max_length=300, blank=True, default="مشاريع سكنية بمواقع مميزة وخيارات تمويل مرنة")
    hero_subtitle_en = models.CharField("Hero subtitle (EN)", max_length=300, blank=True, default="")
    hero_eyebrow = models.CharField("سطر صغير فوق العنوان (اختياري)", max_length=80, blank=True, default="",
                                    help_text="مثال: تطوير عقاري منذ 2010")
    hero_eyebrow_en = models.CharField("Hero eyebrow (EN)", max_length=80, blank=True, default="")
    hero_image = models.ImageField("صورة الواجهة الرئيسية", upload_to="branding/", blank=True, null=True,
                                   validators=[validate_image_file],
                                   help_text="صورة عريضة 1920x1080 أو أكبر. تُستخدم أيضاً كصورة بديلة للفيديو وللمشاركة.")
    hero_video = models.FileField("فيديو الواجهة (اختياري)", upload_to="branding/", blank=True, null=True,
                                  validators=[validate_video_file],
                                  help_text="mp4 أو webm حتى 20MB، 8-15 ثانية، بلا صوت. يتوقف تلقائياً لمن يفضّل تقليل الحركة أو يستخدم توفير البيانات.")
    hero_overlay = models.PositiveSmallIntegerField("عتمة طبقة الواجهة %", default=55, validators=[MaxValueValidator(85)],
                                                    help_text="0 إلى 85. ارفعها إذا كانت الصورة فاتحة ويصعب قراءة النص.")
    story_title = models.CharField("عنوان قصة المطوّر", max_length=160, blank=True, default="",
                                   help_text="اتركه فارغاً لإخفاء قسم «من نحن» من الرئيسية")
    story_title_en = models.CharField("Story title (EN)", max_length=160, blank=True, default="")
    story_body = models.TextField("نص قصة المطوّر", blank=True, default="",
                                  help_text="فقرتان أو ثلاث. افصل الفقرات بسطر فارغ.")
    story_body_en = models.TextField("Story text (EN)", blank=True, default="")
    story_image = models.ImageField("صورة القصة (فريق/مشروع/مؤسس)", upload_to="branding/", blank=True, null=True,
                                    validators=[validate_image_file])
    story_signature = models.CharField("الاسم والمنصب (اختياري)", max_length=120, blank=True, default="",
                                       help_text="مثال: م. فلان، المدير التنفيذي")
    meta_description = models.CharField("وصف الموقع لمحركات البحث", max_length=300, blank=True, default="")
    meta_description_en = models.CharField("Meta description (EN)", max_length=300, blank=True, default="")
    footer_about = models.TextField("نبذة أسفل الموقع", blank=True, default="")
    footer_about_en = models.TextField("Footer about (EN)", blank=True, default="")

    class Meta:
        verbose_name = "إعدادات الموقع (الهوية)"
        verbose_name_plural = "إعدادات الموقع (الهوية)"

    def __str__(self):
        return self.company_name_ar

    @property
    def hero_overlay_alpha(self):
        """عتمة آمنة 0..0.85 كنص CSS (نقطة عشرية ثابتة بغض النظر عن اللغة)."""
        value = max(0, min(85, int(self.hero_overlay or 0)))
        return f"{value / 100:.2f}"

    @staticmethod
    def _contrast_text(hex_color, light="#ffffff", dark="#14181f"):
        """اختر نصاً يحقق أعلى تباين ممكن فوق لون الهوية."""
        from core.colors import contrast_text
        return contrast_text(hex_color, light=light, dark=dark)

    @property
    def on_accent(self):
        return self._contrast_text(self.accent_color)

    @property
    def on_primary(self):
        return self._contrast_text(self.primary_color)

    @property
    def story_paragraphs(self):
        return [p.strip() for p in (self.story_body or "").split("\n\n") if p.strip()]

    @property
    def rega_licence_expired(self):
        from django.utils import timezone
        return self.rega_licence_expiry is not None and self.rega_licence_expiry < timezone.localdate()

    @property
    def wafi_licence_expired(self):
        from django.utils import timezone
        return self.wafi_licence_expiry is not None and self.wafi_licence_expiry < timezone.localdate()

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        from core.images import optimize_instance_images
        optimize_instance_images(self, ["logo", "hero_image", "story_image"])
        cache.delete("site_settings")

    @classmethod
    def load(cls):
        cached = cache.get("site_settings")
        if cached is None:
            cached, _ = cls.objects.get_or_create(pk=1)
            cache.set("site_settings", cached, 300)
        return cached


class AdminMFA(models.Model):
    """تفعيل التحقق الثاني (TOTP) لحساب موظف. يُنشأ بأمر admin_2fa_setup فقط."""

    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="admin_mfa",
                                verbose_name="المستخدم")
    secret = models.CharField("السرّ (base32)", max_length=32)
    confirmed = models.BooleanField("مؤكد", default=False,
                                    help_text="لا يُفرض التحقق إلا بعد تأكيد رمز صحيح")
    created_at = models.DateTimeField("أُنشئ", auto_now_add=True)

    class Meta:
        verbose_name = "تحقق ثانٍ للأدمن"
        verbose_name_plural = "التحقق الثاني للأدمن"

    def __str__(self):
        return f"2FA: {self.user.username}"


class Offer(models.Model):
    """عرض لفترة محدودة يظهر أعلى الصفحة الرئيسية مع عدّاد تنازلي.

    يُدار من لوحة الأدمن: العنوان والوصف ثنائيا اللغة، مشروع مرتبط
    اختياري، وتاريخ انتهاء يخفي العرض تلقائياً بعده.
    """

    title = models.CharField("عنوان العرض", max_length=160)
    title_en = models.CharField("Offer title (EN)", max_length=160, blank=True, default="")
    body = models.CharField("وصف مختصر", max_length=300, blank=True, default="")
    body_en = models.CharField("Short text (EN)", max_length=300, blank=True, default="")
    project = models.ForeignKey("properties.Project", on_delete=models.SET_NULL,
                                null=True, blank=True, related_name="offers",
                                verbose_name="المشروع المرتبط (اختياري)")
    ends_at = models.DateTimeField("ينتهي في")
    is_active = models.BooleanField("مفعّل", default=True)
    created_at = models.DateTimeField("أُنشئ", auto_now_add=True)

    class Meta:
        verbose_name = "عرض لفترة محدودة"
        verbose_name_plural = "العروض المؤقتة"
        ordering = ["ends_at"]

    def __str__(self):
        return self.title

    def is_live(self):
        from django.utils import timezone
        return self.is_active and self.ends_at > timezone.now()


class PrivacyRequest(models.Model):
    """طلب صاحب بيانات: تصدير أو حذف بياناته (مسار حقوق PDPL).

    يُنشأ من نموذج عام في صفحة الخصوصية، ويصل إشعار بريدي لفريق المبيعات،
    ويُتابَع تنفيذه من الأدمن. الحذف الفعلي قرار بشري موثّق وليس آلياً.
    """

    class Kind(models.TextChoices):
        EXPORT = "export", "تصدير بياناتي"
        DELETE = "delete", "حذف بياناتي"
        CORRECT = "correct", "تصحيح بياناتي"

    kind = models.CharField("نوع الطلب", max_length=10, choices=Kind.choices)
    name = models.CharField("الاسم", max_length=160)
    phone = models.CharField("الجوال المسجل لدينا", max_length=30)
    details = models.TextField("تفاصيل إضافية", blank=True)
    handled = models.BooleanField("تمت المعالجة", default=False)
    handled_at = models.DateTimeField("وقت المعالجة", null=True, blank=True)
    created_at = models.DateTimeField("أُنشئ", auto_now_add=True)

    class Meta:
        verbose_name = "طلب خصوصية"
        verbose_name_plural = "طلبات الخصوصية (PDPL)"
        ordering = ["handled", "-created_at"]

    def __str__(self):
        return f"{self.get_kind_display()} - {self.phone}"
