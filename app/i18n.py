"""Server-side texts in the user's interface language (the app itself is translated in the browser).

Used where the server writes words people read: Excel/CSV exports, CSV import errors and
budget notifications. User.lang holds the language; unknown or missing → Russian, the original.
"""

LANGS = ("ru", "en", "zh", "es", "hi", "fr", "ar", "pt")
DEFAULT = "ru"

TEXTS: dict[str, dict[str, str]] = {
    # ---- Excel export
    "sheet_ops": {
        "ru": "Операции", "en": "Transactions", "zh": "交易", "es": "Operaciones",
        "hi": "लेन-देन", "fr": "Opérations", "ar": "العمليات", "pt": "Transações",
    },
    "sheet_totals": {
        "ru": "Итоги", "en": "Totals", "zh": "汇总", "es": "Totales",
        "hi": "कुल", "fr": "Totaux", "ar": "الإجماليات", "pt": "Totais",
    },
    "col_date": {"ru": "Дата", "en": "Date", "zh": "日期", "es": "Fecha", "hi": "तारीख", "fr": "Date", "ar": "التاريخ", "pt": "Data"},
    "col_type": {"ru": "Тип", "en": "Type", "zh": "类型", "es": "Tipo", "hi": "प्रकार", "fr": "Type", "ar": "النوع", "pt": "Tipo"},
    "col_amount": {"ru": "Сумма", "en": "Amount", "zh": "金额", "es": "Importe", "hi": "राशि", "fr": "Montant", "ar": "المبلغ", "pt": "Valor"},
    "col_currency": {"ru": "Валюта", "en": "Currency", "zh": "币种", "es": "Moneda", "hi": "मुद्रा", "fr": "Devise", "ar": "العملة", "pt": "Moeda"},
    "col_account": {"ru": "Счёт", "en": "Account", "zh": "账户", "es": "Cuenta", "hi": "खाता", "fr": "Compte", "ar": "الحساب", "pt": "Conta"},
    "col_category": {"ru": "Категория", "en": "Category", "zh": "分类", "es": "Categoría", "hi": "श्रेणी", "fr": "Catégorie", "ar": "الفئة", "pt": "Categoria"},
    "col_description": {"ru": "Описание", "en": "Description", "zh": "备注", "es": "Descripción", "hi": "विवरण", "fr": "Description", "ar": "الوصف", "pt": "Descrição"},
    "col_amount_in": {
        "ru": "Сумма в {0}", "en": "Amount in {0}", "zh": "金额（{0}）", "es": "Importe en {0}",
        "hi": "राशि ({0})", "fr": "Montant en {0}", "ar": "المبلغ بـ {0}", "pt": "Valor em {0}",
    },
    "col_sum_in": {
        "ru": "Сумма, {0}", "en": "Total, {0}", "zh": "合计（{0}）", "es": "Total, {0}",
        "hi": "कुल, {0}", "fr": "Total, {0}", "ar": "المجموع، {0}", "pt": "Total, {0}",
    },
    "col_count": {
        "ru": "Операций", "en": "Transactions", "zh": "笔数", "es": "Operaciones",
        "hi": "लेन-देन", "fr": "Opérations", "ar": "عدد العمليات", "pt": "Transações",
    },
    "total_in": {
        "ru": "Итого, {0}", "en": "Total, {0}", "zh": "合计（{0}）", "es": "Total, {0}",
        "hi": "कुल, {0}", "fr": "Total, {0}", "ar": "الإجمالي، {0}", "pt": "Total, {0}",
    },
    "income": {"ru": "Доход", "en": "Income", "zh": "收入", "es": "Ingreso", "hi": "आय", "fr": "Revenu", "ar": "دخل", "pt": "Receita"},
    "expense": {"ru": "Расход", "en": "Expense", "zh": "支出", "es": "Gasto", "hi": "खर्च", "fr": "Dépense", "ar": "مصروف", "pt": "Despesa"},
    "no_category": {
        "ru": "Без категории", "en": "No category", "zh": "未分类", "es": "Sin categoría",
        "hi": "बिना श्रेणी", "fr": "Sans catégorie", "ar": "بلا فئة", "pt": "Sem categoria",
    },
    # ---- CSV import: one row
    "err_date": {
        "ru": "непонятная дата «{0}» (нужно 2026-12-01 или 01.12.2026)",
        "en": "unclear date “{0}” (use 2026-12-01 or 01.12.2026)",
        "zh": "无法识别的日期“{0}”（请用 2026-12-01 或 01.12.2026）",
        "es": "fecha no válida «{0}» (usa 2026-12-01 o 01.12.2026)",
        "hi": "तारीख समझ नहीं आई “{0}” (2026-12-01 या 01.12.2026 लिखें)",
        "fr": "date incompréhensible « {0} » (utilisez 2026-12-01 ou 01.12.2026)",
        "ar": "تاريخ غير مفهوم «{0}» (استخدم 2026-12-01 أو 01.12.2026)",
        "pt": "data inválida “{0}” (use 2026-12-01 ou 01.12.2026)",
    },
    "err_amount": {
        "ru": "непонятная сумма «{0}»", "en": "unclear amount “{0}”", "zh": "无法识别的金额“{0}”",
        "es": "importe no válido «{0}»", "hi": "राशि समझ नहीं आई “{0}”", "fr": "montant incompréhensible « {0} »",
        "ar": "مبلغ غير مفهوم «{0}»", "pt": "valor inválido “{0}”",
    },
    "err_zero": {
        "ru": "сумма равна нулю", "en": "the amount is zero", "zh": "金额为零", "es": "el importe es cero",
        "hi": "राशि शून्य है", "fr": "le montant est nul", "ar": "المبلغ صفر", "pt": "o valor é zero",
    },
    "err_big": {
        "ru": "слишком большая сумма", "en": "the amount is too large", "zh": "金额过大", "es": "el importe es demasiado grande",
        "hi": "राशि बहुत बड़ी है", "fr": "montant trop élevé", "ar": "المبلغ كبير جدًا", "pt": "valor grande demais",
    },
    "err_type": {
        "ru": "непонятный тип «{0}» (нужно «Доход» или «Расход»)",
        "en": "unclear type “{0}” (use “income” or “expense”)",
        "zh": "无法识别的类型“{0}”（请用 income 或 expense）",
        "es": "tipo no válido «{0}» (usa «income» o «expense»)",
        "hi": "प्रकार समझ नहीं आया “{0}” (“income” या “expense” लिखें)",
        "fr": "type incompréhensible « {0} » (utilisez « income » ou « expense »)",
        "ar": "نوع غير مفهوم «{0}» (استخدم income أو expense)",
        "pt": "tipo inválido “{0}” (use “income” ou “expense”)",
    },
    "err_no_account": {
        "ru": "нет счёта «{0}» — создайте его или уберите колонку",
        "en": "there is no account “{0}”: create it or remove the column",
        "zh": "没有名为“{0}”的账户：请先创建或删除该列",
        "es": "no existe la cuenta «{0}»: créala o quita la columna",
        "hi": "“{0}” नाम का खाता नहीं है: उसे बनाएँ या कॉलम हटा दें",
        "fr": "le compte « {0} » n’existe pas : créez-le ou supprimez la colonne",
        "ar": "لا يوجد حساب باسم «{0}»: أنشئه أو احذف العمود",
        "pt": "não existe a conta “{0}”: crie-a ou remova a coluna",
    },
    "err_archived": {
        "ru": "счёт «{0}» в архиве — верните его из архива",
        "en": "the account “{0}” is archived: restore it first",
        "zh": "账户“{0}”已归档：请先恢复",
        "es": "la cuenta «{0}» está archivada: restáurala primero",
        "hi": "खाता “{0}” संग्रह में है: पहले उसे वापस लाएँ",
        "fr": "le compte « {0} » est archivé : restaurez-le d’abord",
        "ar": "الحساب «{0}» مؤرشف: أعده أولًا",
        "pt": "a conta “{0}” está arquivada: restaure-a primeiro",
    },
    # ---- CSV import: the whole file
    "file_empty": {
        "ru": "Файл пустой", "en": "The file is empty", "zh": "文件是空的", "es": "El archivo está vacío",
        "hi": "फ़ाइल खाली है", "fr": "Le fichier est vide", "ar": "الملف فارغ", "pt": "O arquivo está vazio",
    },
    "file_big": {
        "ru": "Файл слишком большой (максимум 2 МБ)", "en": "The file is too large (max 2 MB)",
        "zh": "文件太大（最大 2 MB）", "es": "El archivo es demasiado grande (máx. 2 MB)",
        "hi": "फ़ाइल बहुत बड़ी है (अधिकतम 2 MB)", "fr": "Le fichier est trop volumineux (2 Mo max.)",
        "ar": "الملف كبير جدًا (الحد الأقصى 2 ميغابايت)", "pt": "O arquivo é grande demais (máx. 2 MB)",
    },
    "file_encoding": {
        "ru": "Не удалось прочитать файл: неизвестная кодировка", "en": "Could not read the file: unknown text encoding",
        "zh": "无法读取文件：未知的文本编码", "es": "No se pudo leer el archivo: codificación desconocida",
        "hi": "फ़ाइल पढ़ी नहीं जा सकी: अज्ञात एन्कोडिंग", "fr": "Impossible de lire le fichier : encodage inconnu",
        "ar": "تعذّرت قراءة الملف: ترميز نص غير معروف", "pt": "Não foi possível ler o arquivo: codificação desconhecida",
    },
    "file_columns": {
        "ru": "В первой строке файла нужны колонки «Дата» и «Сумма» (date и amount)",
        "en": "The first row needs the columns date and amount",
        "zh": "文件第一行需要 date 和 amount 两列",
        "es": "La primera fila necesita las columnas date y amount",
        "hi": "फ़ाइल की पहली पंक्ति में date और amount कॉलम चाहिए",
        "fr": "La première ligne doit contenir les colonnes date et amount",
        "ar": "يجب أن يحتوي السطر الأول على العمودين date وamount",
        "pt": "A primeira linha precisa das colunas date e amount",
    },
    "file_rows": {
        "ru": "Слишком много строк (максимум {0})", "en": "Too many rows (max {0})", "zh": "行数太多（最多 {0} 行）",
        "es": "Demasiadas filas (máx. {0})", "hi": "बहुत अधिक पंक्तियाँ (अधिकतम {0})", "fr": "Trop de lignes ({0} max.)",
        "ar": "عدد الأسطر كبير جدًا (الحد الأقصى {0})", "pt": "Linhas demais (máx. {0})",
    },
    # ---- budget notifications
    "push_warn_title": {
        "ru": "{0}: потрачено {1}% лимита", "en": "{0}: {1}% of the limit spent", "zh": "{0}：已用预算的 {1}%",
        "es": "{0}: gastado el {1}% del límite", "hi": "{0}: सीमा का {1}% खर्च", "fr": "{0} : {1} % du plafond dépensé",
        "ar": "{0}: أُنفق {1}% من الحد", "pt": "{0}: {1}% do limite gasto",
    },
    "push_warn_body": {
        "ru": "Осталось {0} до конца месяца", "en": "{0} left for the rest of the month", "zh": "本月还剩 {0}",
        "es": "Quedan {0} hasta fin de mes", "hi": "महीने के बाकी दिनों के लिए {0} बचे हैं", "fr": "Il reste {0} jusqu’à la fin du mois",
        "ar": "تبقّى {0} حتى نهاية الشهر", "pt": "Restam {0} até o fim do mês",
    },
    "push_over_title": {
        "ru": "{0}: лимит превышен", "en": "{0}: limit exceeded", "zh": "{0}：已超出预算", "es": "{0}: límite superado",
        "hi": "{0}: सीमा पार हो गई", "fr": "{0} : plafond dépassé", "ar": "{0}: تم تجاوز الحد", "pt": "{0}: limite ultrapassado",
    },
    "push_over_body": {
        "ru": "Потрачено {0} из {1}", "en": "{0} spent of {1}", "zh": "已花 {0}，预算 {1}", "es": "Gastado {0} de {1}",
        "hi": "{1} में से {0} खर्च", "fr": "{0} dépensés sur {1}", "ar": "أُنفق {0} من {1}", "pt": "Gasto {0} de {1}",
    },
    "push_test_title": {
        "ru": "Уведомления включены", "en": "Notifications are on", "zh": "通知已开启", "es": "Notificaciones activadas",
        "hi": "सूचनाएँ चालू हैं", "fr": "Notifications activées", "ar": "الإشعارات مفعّلة", "pt": "Notificações ativadas",
    },
    "push_test_body": {
        "ru": "Сообщим, когда по бюджету потрачено 80% и 100% лимита.",
        "en": "We’ll tell you when a budget reaches 80% and 100% of its limit.",
        "zh": "当预算用到 80% 和 100% 时会通知你。",
        "es": "Te avisaremos cuando un presupuesto llegue al 80 % y al 100 % del límite.",
        "hi": "जब किसी बजट का 80% और 100% खर्च हो जाएगा, हम बताएँगे।",
        "fr": "Nous vous préviendrons quand un budget atteint 80 % et 100 % du plafond.",
        "ar": "سنخبرك عندما تصل الميزانية إلى 80٪ و100٪ من حدها.",
        "pt": "Avisaremos quando um orçamento chegar a 80% e 100% do limite.",
    },
}


def pick(lang: str | None) -> str:
    """A supported language code; anything else → Russian."""
    lang = (lang or "").strip().lower()[:2]
    return lang if lang in LANGS else DEFAULT


def tr(lang: str | None, key: str, *args) -> str:
    """Text for `key` in `lang` with {0}, {1}… filled in (Russian if a translation is missing)."""
    texts = TEXTS[key]
    text = texts.get(pick(lang)) or texts[DEFAULT]
    for i, value in enumerate(args):
        text = text.replace("{%d}" % i, str(value))
    return text


def all_words(key: str) -> set[str]:
    """Every translation of `key`, lowercase (to recognise them in imported files)."""
    return {t.lower() for t in TEXTS[key].values()}
