from . import regional_i18n

CONTACT_FIELDS = {
    "zh": (
        "产品名称、品种和所需规格（如尺寸、等级或成熟度）",
        "采购数量及单位（公斤、吨或箱），单次采购或采购频率",
        "包装方式、每箱净重和标签要求",
        "目的国家、城市或港口，期望到货日期",
        "贸易条款（如 FOB、CIF）及所需检验、检疫或其他文件",
        "公司名称、联系人和方便接收回复的联系方式",
    ),
    "en": (
        "Product, variety and specifications such as size, grade or maturity",
        "Order quantity and unit, plus one-off or recurring order frequency",
        "Packaging, net weight per carton and labelling requirements",
        "Destination country, city or port, and requested delivery date",
        "Trade terms such as FOB or CIF, and any inspection, quarantine or other required documents",
        "Company name, contact person and preferred way to receive a reply",
    ),
    "ru": (
        "Продукт, сорт и характеристики, например размер, класс или зрелость",
        "Количество и единица измерения, разовая закупка или регулярность заказов",
        "Упаковка, вес нетто коробки и требования к маркировке",
        "Страна, город или порт назначения и желаемая дата поставки",
        "Условия поставки, например FOB или CIF, и необходимые документы для инспекции и карантина",
        "Компания, контактное лицо и удобный способ получения ответа",
    ),
    "ar": (
        "اسم المنتج والصنف والمواصفات مثل الحجم أو الدرجة أو النضج",
        "الكمية والوحدة، وهل الطلب لمرة واحدة أم متكرر",
        "التعبئة والوزن الصافي للكرتون ومتطلبات الملصقات",
        "بلد الوجهة والمدينة أو الميناء وتاريخ التسليم المطلوب",
        "شروط التجارة مثل FOB أو CIF والوثائق المطلوبة للفحص أو الحجر",
        "اسم الشركة واسم جهة الاتصال وطريقة التواصل المفضلة للرد",
    ),
    "hy": (
        "Ապրանքի անվանումը, տեսակը և բնութագրերը՝ չափսը, դասը կամ հասունությունը",
        "Քանակը, չափման միավորը և պատվերի հաճախականությունը",
        "Փաթեթավորումը, տուփի զուտ քաշը և մակնշման պահանջները",
        "Նպատակակետ երկիրը, քաղաքը կամ նավահանգիստը և առաքման ցանկալի օրը",
        "Առևտրի պայմանները՝ օրինակ FOB կամ CIF, և ստուգման կամ կարանտինի փաստաթղթերը",
        "Ընկերության անվանումը, կոնտակտային անձը և պատասխանի նախընտրելի եղանակը",
    ),
}

COPY = {
    "zh": ("请在消息中提供以下信息", "预计在 {days} 个工作日内首次回复。", "预计在 1 个工作日内首次回复。",
           "浏览产品目录，通过商务联系发送采购需求。", "请通过商务联系发送采购需求。",
           "我们使用你通过商务联系提供的信息处理并回复采购需求。如对个人信息处理有疑问，请联系我们。"),
    "en": ("What to include in your message", "Expect an initial reply within {days} business days.", "Expect an initial reply within one business day.",
           "Browse the product catalog and contact our sales team with your purchasing requirements.", "Contact our sales team with your purchasing requirements.",
           "We use information you share through our business contact channels to respond to your request. Contact us with questions about your information."),
    "ru": ("Что указать в сообщении", "Ожидайте первого ответа в течение {days} рабочих дней.", "Ожидайте первого ответа в течение одного рабочего дня.",
           "Просмотрите каталог и сообщите нам условия закупки.", "Свяжитесь с нами по вопросам закупки.",
           "Мы используем данные из вашего сообщения для обработки запроса. Свяжитесь с нами по вопросам о ваших данных."),
    "ar": ("المعلومات المطلوبة في رسالتك", "نتوقع إرسال رد أولي خلال {days} أيام عمل.", "نتوقع إرسال رد أولي خلال يوم عمل واحد.",
           "تصفح كتالوج المنتجات وتواصل معنا لإرسال متطلبات الشراء.", "تواصل معنا لإرسال متطلبات الشراء.",
           "نستخدم المعلومات التي ترسلها للرد على طلبك. تواصل معنا للاستفسار عن بياناتك."),
    "hy": ("Ի՞նչ նշել հաղորդագրության մեջ", "Առաջին պատասխանը սպասվում է {days} աշխատանքային օրվա ընթացքում։", "Առաջին պատասխանը սպասվում է մեկ աշխատանքային օրվա ընթացքում։",
           "Դիտեք ապրանքների կատալոգը և կապվեք մեզ հետ՝ ներկայացնելու գնման պահանջները։", "Կապվեք մեզ հետ գնման պահանջները ներկայացնելու համար։",
           "Ձեր հաղորդած տեղեկություններն օգտագործում ենք հարցմանը պատասխանելու համար։ Տվյալների վերաբերյալ հարցերով կապվեք մեզ հետ։"),
}


CONTACT_FIELDS.update(regional_i18n.CONTACT_FIELDS)
COPY.update(regional_i18n.CONTACT)


def contact_copy(locale, reply_days):
    locale = locale if locale in COPY else "en"
    heading, period, one_day, intro, prompt, privacy = COPY[locale]
    lo, hi = reply_days
    days = str(hi) if lo == hi else f"{lo}–{hi}"
    return dict(heading=heading, fields=CONTACT_FIELDS[locale], reply=one_day if hi == 1 else period.format(days=days),
                intro=intro, inquiry_prompt=prompt, privacy_body=privacy)
