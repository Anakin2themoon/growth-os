"""Interface labels for the public portal's category, stats, guide and footer sections."""
KEYS = ("categories", "items_n", "stat_products", "stat_categories", "stat_markets", "stat_languages",
        "guides", "questions", "view_all", "quick_links", "read_answer", "hs_code", "cn_code",
        "process_task", "process_output", "process_more")
# HS heading (first 6 digits, international) and the full Chinese national tariff code.
CODE_LABELS = {
    "en": ("HS code", "China customs code"), "zh": ("HS 编码", "中国海关商品编码"),
    "ru": ("Код ГС (HS)", "Код по таможенному тарифу КНР"), "ar": ("رمز النظام المنسق (HS)", "رمز الجمارك الصينية"),
    "hy": ("ՀԱ կոդ (HS)", "Չինաստանի մաքսային կոդ"), "kk": ("HS коды", "ҚХР кедендік коды"),
    "uz": ("HS kodi", "XXR bojxona kodi"), "vi": ("Mã HS", "Mã hải quan Trung Quốc"),
    "th": ("รหัส HS", "รหัสศุลกากรจีน"), "id": ("Kode HS", "Kode pabean Tiongkok"),
    "ms": ("Kod HS", "Kod kastam China"),
}
# Column labels for the buying-process timeline and the home-page link to the full process.
PROCESS_LABELS = {
    "en": ("Core tasks", "Main deliverables", "See the full process"),
    "zh": ("核心任务", "主要产出", "查看完整流程"),
    "ru": ("Основные задачи", "Основные документы", "Весь процесс"),
    "ar": ("المهام الرئيسية", "المخرجات الرئيسية", "عرض المراحل كاملة"),
    "hy": ("Հիմնական առաջադրանքներ", "Հիմնական արդյունքներ", "Տեսնել ամբողջ գործընթացը"),
    "kk": ("Негізгі міндеттер", "Негізгі нәтижелер", "Толық процесті көру"),
    "uz": ("Asosiy vazifalar", "Asosiy natijalar", "To‘liq jarayonni ko‘rish"),
    "vi": ("Công việc chính", "Kết quả chính", "Xem toàn bộ quy trình"),
    "th": ("งานหลัก", "เอกสารที่ได้", "ดูขั้นตอนทั้งหมด"),
    "id": ("Tugas utama", "Hasil utama", "Lihat seluruh proses"),
    "ms": ("Tugas utama", "Hasil utama", "Lihat keseluruhan proses"),
}
TEXT = {
    "en": ("Product categories", "{n} products", "Products", "Categories", "Destination markets", "Languages",
           "Procurement guides", "Buying questions", "View all", "Quick links", "Read the answer"),
    "zh": ("产品分类", "{n} 个品类", "产品", "分类", "目的市场", "语言",
           "采购指南", "采购问答", "查看全部", "快速链接", "查看解答"),
    "ru": ("Категории продукции", "{n} позиций", "Позиции", "Категории", "Рынки назначения", "Языки",
           "Руководства по закупке", "Вопросы о закупке", "Смотреть все", "Быстрые ссылки", "Читать ответ"),
    "ar": ("فئات المنتجات", "{n} منتجات", "المنتجات", "الفئات", "أسواق الوجهة", "اللغات",
           "أدلة الشراء", "أسئلة الشراء", "عرض الكل", "روابط سريعة", "اقرأ الإجابة"),
    "hy": ("Ապրանքների կատեգորիաներ", "{n} ապրանք", "Ապրանքներ", "Կատեգորիաներ", "Նպատակային շուկաներ", "Լեզուներ",
           "Գնման ուղեցույցներ", "Գնման հարցեր", "Տեսնել բոլորը", "Արագ հղումներ", "Կարդալ պատասխանը"),
    "kk": ("Өнім санаттары", "{n} өнім", "Өнімдер", "Санаттар", "Жеткізу нарықтары", "Тілдер",
           "Сатып алу нұсқаулықтары", "Сатып алу сұрақтары", "Барлығын көру", "Жылдам сілтемелер", "Жауапты оқу"),
    "uz": ("Mahsulot toifalari", "{n} ta mahsulot", "Mahsulotlar", "Toifalar", "Yetkazish bozorlari", "Tillar",
           "Xarid qo‘llanmalari", "Xarid savollari", "Barchasini ko‘rish", "Tezkor havolalar", "Javobni o‘qish"),
    "vi": ("Danh mục sản phẩm", "{n} sản phẩm", "Sản phẩm", "Danh mục", "Thị trường đích", "Ngôn ngữ",
           "Hướng dẫn thu mua", "Câu hỏi thu mua", "Xem tất cả", "Liên kết nhanh", "Xem câu trả lời"),
    "th": ("หมวดหมู่สินค้า", "{n} รายการ", "สินค้า", "หมวดหมู่", "ตลาดปลายทาง", "ภาษา",
           "คู่มือการจัดซื้อ", "คำถามการจัดซื้อ", "ดูทั้งหมด", "ลิงก์ด่วน", "อ่านคำตอบ"),
    "id": ("Kategori produk", "{n} produk", "Produk", "Kategori", "Pasar tujuan", "Bahasa",
           "Panduan pengadaan", "Pertanyaan pembelian", "Lihat semua", "Tautan cepat", "Baca jawaban"),
    "ms": ("Kategori produk", "{n} produk", "Produk", "Kategori", "Pasaran destinasi", "Bahasa",
           "Panduan perolehan", "Soalan pembelian", "Lihat semua", "Pautan pantas", "Baca jawapan"),
}


def layout_text(locale):
    return dict(zip(KEYS, TEXT.get(locale, TEXT["en"]) + CODE_LABELS.get(locale, CODE_LABELS["en"])
                         + PROCESS_LABELS.get(locale, PROCESS_LABELS["en"])))
