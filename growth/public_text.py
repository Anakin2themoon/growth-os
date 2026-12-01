PUBLIC_KEYS = ("intro","featured","no_stock","privacy_body","consent","submit","saved","sign_in","signed_in","sign_out","rfq_unavailable","rfq_help")

COPY = {
    "en": (
        "Explore the sourcing catalog and send a purchase inquiry.",
        "Featured products", "Availability, specifications and origin are confirmed when you inquire.",
        "We use your verified Google email and the information you submit to review and respond to your inquiry. Contact us for questions about your information.",
        "I agree to the use of this information to respond to my inquiry.",
        "Send inquiry", "Your inquiry has been received.", "Sign in with Google", "Signed in as", "Sign out",
        "Online inquiries are currently unavailable.", "Sign in with Google to send a purchase inquiry."),
    "zh": (
        "浏览采购目录，提交产品规格、数量及目的地等采购需求。",
        "重点产品", "供应情况、规格与产地以询盘确认结果为准。",
        "我们使用经 Google 验证的邮箱及你提交的信息处理并回复询盘。如对个人信息处理有疑问，请联系我们。",
        "我同意使用所填信息处理和回复本次询盘。",
        "提交询盘", "已收到你的询盘。", "使用 Google 账号登录", "已登录", "退出登录",
        "在线询盘暂不可用。", "使用 Google 账号登录后即可提交采购询盘。"),
    "ru": (
        "Просмотрите каталог и отправьте запрос на закупку.",
        "Основные позиции", "Наличие, характеристики и происхождение подтверждаются по запросу.",
        "Мы используем подтверждённый адрес Google и данные формы для обработки запроса. По вопросам о данных свяжитесь с нами.",
        "Я согласен на использование данных для ответа на мой запрос.",
        "Отправить запрос", "Ваш запрос получен.", "Войти через Google", "Вы вошли как", "Выйти",
        "Онлайн-запросы временно недоступны.", "Войдите через Google, чтобы отправить запрос."),
    "ar": (
        "تصفح كتالوج التوريد وأرسل استفسار الشراء.",
        "المنتجات المختارة", "يتم تأكيد التوافر والمواصفات والمنشأ عند الاستفسار.",
        "نستخدم بريدك الإلكتروني الذي تحققت منه Google والبيانات المرسلة للرد على استفسارك. اتصل بنا للاستفسار عن بياناتك.",
        "أوافق على استخدام البيانات للرد على استفساري.",
        "إرسال الاستفسار", "تم استلام استفسارك.", "تسجيل الدخول باستخدام Google", "تم تسجيل الدخول باسم", "تسجيل الخروج",
        "الاستفسارات عبر الإنترنت غير متاحة حاليًا.", "سجّل الدخول باستخدام Google لإرسال استفسار شراء."),
    "hy": (
        "Դիտեք մատակարարման կատալոգը և ուղարկեք գնման հարցում։",
        "Առաջնահերթ ապրանքներ", "Առկայությունը, բնութագրերը և ծագումը հաստատվում են ըստ հարցման։",
        "Հարցումը մշակելու և պատասխանելու համար օգտագործում ենք Google-ի հաստատած էլ․ հասցեն ու ներկայացված տվյալները։ Տվյալների հարցերով կապվեք մեզ հետ։",
        "Համաձայն եմ, որ տվյալներն օգտագործվեն հարցմանն արձագանքելու համար։",
        "Ուղարկել հարցումը", "Ձեր հարցումը ստացվել է։", "Մուտք գործել Google-ով", "Մուտք եք գործել որպես", "Դուրս գալ",
        "Առցանց հարցումները ներկայումս անհասանելի են։", "Գնման հարցում ուղարկելու համար մուտք գործեք Google-ով։"),
}


def public_copy(locale, *, localized_only=False):
    if localized_only and locale not in COPY:
        return {}
    return dict(zip(PUBLIC_KEYS,COPY.get(locale,COPY["en"])))
