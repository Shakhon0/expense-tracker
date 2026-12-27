"""Builds app/static/privacy/<lang>.html, the privacy policy in every interface language.

Edit the texts here and run:  python -m scripts.build_privacy
Russian is the original; the other languages are translations of it.
{OP} → operator name, {LINK} → contact email link, {SHORT} → " at <email>" (filled by privacy.js).
"""

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "app" / "static" / "privacy"
NAMES = {
    "ru": "Русский",
    "en": "English",
    "cs": "Čeština",
    "zh": "中文",
    "es": "Español",
    "hi": "हिन्दी",
    "fr": "Français",
    "ar": "العربية",
    "pt": "Português",
}
RTL = {"ar"}

T = {}

T["ru"] = dict(
    title="Конфиденциальность — Мои деньги",
    back="← Мои деньги",
    h1="Как «Мои деньги» обращаются с вашими данными",
    updated="Действует с 24 декабря 2026 года",
    short_head="Коротко:",
    short=[
        "Мы храним только то, что нужно для работы учёта: email, пароль в зашифрованном виде и ваши записи о деньгах.",
        "Не продаём и не передаём данные рекламщикам, нет рекламы, аналитики и следящих cookie.",
        "Все данные можно скачать (Excel/CSV) и удалить вместе с аккаунтом в любой момент — прямо в приложении.",
    ],
    h_who="Кто отвечает за данные",
    who1="«Мои деньги» — личный некоммерческий проект{OP}. Он отвечает за ваши данные как их администратор (správce) по Общему регламенту ЕС о защите данных (GDPR).",
    who2="По любым вопросам о данных пишите на {LINK}. Отвечаем в течение 30 дней, обычно быстрее.",
    h_data="Какие данные мы храним",
    th_what="Что",
    th_why="Зачем",
    rows=[
        ("Email", "Вход в аккаунт и письмо для сброса пароля."),
        ("Пароль", "Только в виде необратимого хеша (Argon2id): сам пароль не знает никто, включая нас."),
        (
            "Ваши записи: операции, суммы, комментарии, категории, счета, переводы, бюджеты, регулярные платежи, цели",
            "Это и есть учёт — без них приложение не работает.",
        ),
        (
            "Язык интерфейса и основная валюта",
            "Чтобы выгрузки, сообщения об ошибках и уведомления были на вашем языке и в вашей валюте.",
        ),
        (
            "Траты из Apple Pay / Android, если вы сами включили автоматизацию: сумма, магазин, название карты",
            "Чтобы операция добавилась сама. Номер карты не передаётся и не хранится.",
        ),
        ("Личные ключи для автоматизаций", "Только хеш ключа и дата последнего использования."),
        (
            "Подписка на уведомления, если вы их включили: адрес службы уведомлений вашего устройства и ключи шифрования",
            "Чтобы сообщить, что потрачено 80% или 100% лимита бюджета. Удаляется, когда вы выключаете уведомления.",
        ),
        (
            "IP-адрес",
            "Временно, только в памяти сервера, чтобы ограничить подбор паролей. Не записывается в базу. Хостинг Render сам хранит технические журналы запросов (IP, время) ограниченное время.",
        ),
        (
            "Вопросы помощнику, если вы им пользуетесь",
            "Вопрос и данные, нужные для ответа (суммы, категории, комментарии, счета), передаются Anthropic, чтобы модель Claude ответила. Переписку мы не храним — только число вопросов за день, для дневного лимита.",
        ),
    ],
    note="Мы не просим и не храним номера карт, банковские пароли, паспортные данные. Пожалуйста, не пишите их в комментарии к операциям.",
    h_basis="На каком основании",
    basis="Данные нужны, чтобы предоставить вам сервис, которым вы решили пользоваться (статья 6(1)(b) GDPR — исполнение договора). Ничего сверх этого мы с данными не делаем.",
    h_access="Кто ещё имеет к ним доступ",
    access="Только технические подрядчики, без которых сайт не может работать. Они обрабатывают данные по нашему поручению и не используют их в своих целях:",
    vendors=[
        "<b>Render Services, Inc.</b> (США) — хостинг сайта; сервер находится во Франкфурте (Германия).",
        "<b>Neon, Inc.</b> (США) — база данных PostgreSQL, где хранятся ваши записи; сервер базы находится во Франкфурте (Германия, AWS).",
        "<b>GitHub, Inc.</b> (США) — хранилище кода проекта; там же хранятся еженедельные резервные копии базы данных, зашифрованные паролем (AES-256), не дольше 90 дней.",
        "<b>Google</b> (Gmail) — только для отправки писем «Сброс пароля», если вы его запросили.",
        "<b>Apple, Google или Mozilla</b> — службы уведомлений вашего телефона или браузера, если вы включили уведомления. Они доставляют зашифрованное сообщение с названием категории и суммами.",
        "<b>Anthropic, PBC</b> (США) — модель Claude для помощника «Спросите про свои деньги»; получает вопрос и нужные для ответа данные, только когда вы задаёте вопрос. Не использует их для обучения моделей.",
    ],
    access2="Серверы с вашими данными находятся в ЕС, но подрядчики — компании из США, поэтому их сотрудники и службы поддержки могут иметь к ним доступ из-за пределов ЕС. Курсы валют мы загружаем с сайта Чешского национального банка — при этом никакие ваши данные туда не отправляются. Шрифты и все файлы сайта загружаются с нашего сервера, без Google Fonts и подобных сервисов.",
    h_keep="Сколько храним",
    keep="Пока у вас есть аккаунт. Когда вы удаляете аккаунт, все ваши данные сразу удаляются из базы. В резервных копиях они могут оставаться до окончания срока хранения копий — не дольше 90 дней, — после чего исчезают и там. Копии используются только для восстановления после сбоя.",
    h_browser="Что хранится в вашем браузере",
    browser="В памяти браузера (localStorage) — ключ входа, ваш email для подстановки в форму, выбранные язык и тема. Это нужно для работы приложения; cookie для рекламы и аналитики нет, поэтому и баннера с согласием нет.",
    h_rights="Ваши права",
    rights=[
        "<b>Получить свои данные</b> — меню «Ещё» → «Скачать или загрузить данные» (Excel или CSV).",
        "<b>Исправить</b> — любую запись можно изменить в приложении.",
        "<b>Удалить всё</b> — меню «Ещё» → «Удалить аккаунт». Это необратимо.",
        "<b>Узнать подробности, возразить или ограничить обработку</b> — напишите нам{SHORT}.",
        '<b>Пожаловаться</b> в надзорный орган — Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="Безопасность",
    security="Соединение с сайтом шифруется (HTTPS). Пароли хранятся только в виде хеша, вход защищён от подбора: после нескольких неверных попыток он временно блокируется. После смены пароля все старые входы на других устройствах закрываются.",
    h_age="Возраст",
    age="Сервис не предназначен для детей младше 15 лет.",
    h_changes="Изменения",
    changes="Если правила изменятся, мы обновим эту страницу и дату вверху. О существенных изменениях сообщим в приложении.",
    op_prefix=", который ведёт ",
    contact_prefix=" на ",
)

T["en"] = dict(
    title="Privacy — My Money",
    back="← My Money",
    h1="How My Money handles your data",
    updated="Effective from 24 December 2026",
    short_head="In short:",
    short=[
        "We store only what the app needs to work: your email, your password in hashed form and your money records.",
        "We don’t sell data or share it with advertisers. No ads, no analytics, no tracking cookies.",
        "You can download all your data (Excel/CSV) and delete it together with your account at any time, right in the app.",
    ],
    h_who="Who is responsible for the data",
    who1="My Money is a personal non-commercial project{OP}. It is responsible for your data as its controller (správce) under the EU General Data Protection Regulation (GDPR).",
    who2="For any question about your data, write to {LINK}. We reply within 30 days, usually sooner.",
    h_data="What data we store",
    th_what="What",
    th_why="Why",
    rows=[
        ("Email", "To sign in and to send the password reset email."),
        ("Password", "Only as an irreversible hash (Argon2id): nobody knows the password itself, including us."),
        (
            "Your records: transactions, amounts, notes, categories, accounts, transfers, budgets, recurring payments, goals",
            "This is the bookkeeping itself; the app can’t work without it.",
        ),
        (
            "Interface language and main currency",
            "So that exports, error messages and notifications come in your language and currency.",
        ),
        (
            "Apple Pay / Android payments, if you turned the automation on yourself: amount, shop, card name",
            "So the transaction is added automatically. The card number is never sent or stored.",
        ),
        ("Personal keys for automations", "Only a hash of the key and the date it was last used."),
        (
            "Notification subscription, if you turned notifications on: the address of your device’s notification service and encryption keys",
            "To tell you when 80% or 100% of a budget limit is spent. Deleted when you turn notifications off.",
        ),
        (
            "IP address",
            "Temporarily, only in the server’s memory, to limit password guessing. Never written to the database. The host Render keeps its own technical request logs (IP, time) for a limited time.",
        ),
        (
            "Questions to the assistant, if you use it",
            "The question and the data needed to answer it (amounts, categories, comments, accounts) are passed to Anthropic so the Claude model can answer. We don’t keep the conversation — only the number of questions per day, for the daily limit.",
        ),
    ],
    note="We don’t ask for or store card numbers, bank passwords or ID documents. Please don’t write them in transaction notes.",
    h_basis="Legal basis",
    basis="We need the data to provide the service you chose to use (Article 6(1)(b) GDPR, performance of a contract). We do nothing else with it.",
    h_access="Who else can access it",
    access="Only technical providers without whom the site can’t run. They process the data on our behalf and don’t use it for their own purposes:",
    vendors=[
        "<b>Render Services, Inc.</b> (USA): website hosting; the server is in Frankfurt (Germany).",
        "<b>Neon, Inc.</b> (USA): the PostgreSQL database with your records; the database server is in Frankfurt (Germany, AWS).",
        "<b>GitHub, Inc.</b> (USA): the project’s code; it also keeps weekly database backups, encrypted with a password (AES-256), for up to 90 days.",
        "<b>Google</b> (Gmail): only to send “Reset password” emails when you ask for one.",
        "<b>Apple, Google or Mozilla</b>: the notification service of your phone or browser, if you turned notifications on. They deliver an encrypted message with the category name and amounts.",
        "<b>Anthropic, PBC</b> (USA): the Claude model behind the “Ask about your money” assistant; it receives the question and the data needed to answer it, only when you ask. It does not use them to train its models.",
    ],
    access2="The servers with your data are in the EU, but the providers are US companies, so their staff and support services may access it from outside the EU. We download exchange rates from the Czech National Bank’s website; none of your data is sent there. Fonts and all site files load from our own server, without Google Fonts or similar services.",
    h_keep="How long we keep it",
    keep="As long as you have an account. When you delete your account, all your data is removed from the database at once. It may remain in backups until they expire, at most 90 days, and then disappears there too. Backups are used only to recover from a failure.",
    h_browser="What is stored in your browser",
    browser="In the browser’s storage (localStorage): your sign-in key, your email to fill in the form, and your chosen language and theme. The app needs these to work; there are no advertising or analytics cookies, so there is no consent banner either.",
    h_rights="Your rights",
    rights=[
        "<b>Get your data</b>: “More” menu → “Download or upload data” (Excel or CSV).",
        "<b>Correct it</b>: any record can be edited in the app.",
        "<b>Delete everything</b>: “More” menu → “Delete account”. This can’t be undone.",
        "<b>Ask for details, object or restrict processing</b>: write to us{SHORT}.",
        '<b>Complain</b> to the supervisory authority: Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="Security",
    security="The connection to the site is encrypted (HTTPS). Passwords are stored only as hashes, and sign-in is protected against guessing: after several wrong attempts it is blocked for a while. After a password change, all old sign-ins on other devices are closed.",
    h_age="Age",
    age="The service is not intended for children under 15.",
    h_changes="Changes",
    changes="If these rules change, we will update this page and the date at the top. We will announce important changes in the app.",
    op_prefix=", run by ",
    contact_prefix=" at ",
)

T["cs"] = dict(
    title="Ochrana soukromí — Moje peníze",
    back="← Moje peníze",
    h1="Jak aplikace Moje peníze nakládá s vašimi daty",
    updated="Platí od 24. prosince 2026",
    short_head="Stručně:",
    short=[
        "Ukládáme jen to, co aplikace potřebuje: váš e-mail, heslo v podobě hashe a vaše záznamy o penězích.",
        "Data neprodáváme ani nepředáváme inzerentům. Žádné reklamy, žádná analytika, žádné sledovací cookies.",
        "Všechna data si můžete kdykoli stáhnout (Excel/CSV) a smazat i s uživatelským účtem přímo v aplikaci.",
    ],
    h_who="Kdo za data odpovídá",
    who1="Moje peníze jsou osobní nekomerční projekt{OP}. Za vaše data odpovídá jako jejich správce podle obecného nařízení EU o ochraně osobních údajů (GDPR).",
    who2="S jakýmkoli dotazem ohledně dat pište na {LINK}. Odpovídáme do 30 dnů, obvykle dříve.",
    h_data="Jaká data ukládáme",
    th_what="Co",
    th_why="Proč",
    rows=[
        ("E-mail", "K přihlášení a k zaslání e-mailu pro obnovu hesla."),
        ("Heslo", "Jen jako nevratný hash (Argon2id): samotné heslo nezná nikdo, ani my."),
        (
            "Vaše záznamy: transakce, částky, poznámky, kategorie, účty, převody, rozpočty, pravidelné platby, cíle",
            "To je samotná evidence, bez nich aplikace nefunguje.",
        ),
        ("Jazyk rozhraní a hlavní měna", "Aby exporty, chybové zprávy a oznámení byly ve vašem jazyce a měně."),
        (
            "Platby z Apple Pay / Androidu, pokud jste si automatizaci sami zapnuli: částka, obchod, název karty",
            "Aby se transakce přidala sama. Číslo karty se neposílá ani neukládá.",
        ),
        ("Osobní klíče pro automatizace", "Jen hash klíče a datum posledního použití."),
        (
            "Odběr oznámení, pokud jste je zapnuli: adresa oznamovací služby vašeho zařízení a šifrovací klíče",
            "Abychom vám dali vědět, že je utraceno 80 % nebo 100 % limitu rozpočtu. Smaže se, když oznámení vypnete.",
        ),
        (
            "IP adresa",
            "Dočasně, jen v paměti serveru, kvůli omezení hádání hesel. Do databáze se nezapisuje. Hosting Render si po omezenou dobu ukládá vlastní technické záznamy požadavků (IP, čas).",
        ),
        (
            "Otázky pro asistenta, pokud ho používáte",
            "Otázka a data potřebná k odpovědi (částky, kategorie, poznámky, účty) se předají společnosti Anthropic, aby mohl model Claude odpovědět. Konverzaci neukládáme, jen počet otázek za den kvůli dennímu limitu.",
        ),
    ],
    note="Nežádáme ani neukládáme čísla karet, hesla do banky ani údaje z dokladů. Do poznámek k transakcím je prosím nepište.",
    h_basis="Právní základ",
    basis="Data potřebujeme k poskytování služby, kterou jste se rozhodli používat (čl. 6 odst. 1 písm. b) GDPR, plnění smlouvy). Nic dalšího s nimi neděláme.",
    h_access="Kdo další k nim má přístup",
    access="Jen techničtí dodavatelé, bez kterých web nemůže fungovat. Zpracovávají data z našeho pověření a nepoužívají je pro vlastní účely:",
    vendors=[
        "<b>Render Services, Inc.</b> (USA): hosting webu; server je ve Frankfurtu (Německo).",
        "<b>Neon, Inc.</b> (USA): databáze PostgreSQL s vašimi záznamy; databázový server je ve Frankfurtu (Německo, AWS).",
        "<b>GitHub, Inc.</b> (USA): kód projektu; jsou tam i týdenní zálohy databáze zašifrované heslem (AES-256), nejvýš 90 dnů.",
        "<b>Google</b> (Gmail): jen k odeslání e-mailu pro obnovu hesla, když o něj požádáte.",
        "<b>Apple, Google nebo Mozilla</b>: oznamovací služba vašeho telefonu nebo prohlížeče, pokud jste oznámení zapnuli. Doručují zašifrovanou zprávu s názvem kategorie a částkami.",
        "<b>Anthropic, PBC</b> (USA): model Claude pro asistenta „Zeptejte se na své peníze“; dostane otázku a data potřebná k odpovědi, jen když se zeptáte. Nepoužívá je k trénování modelů.",
    ],
    access2="Servery s vašimi daty jsou v EU, ale dodavatelé jsou americké firmy, takže k nim jejich zaměstnanci a podpora mohou mít přístup i mimo EU. Kurzy měn stahujeme z webu České národní banky; žádná vaše data se tam neposílají. Písma a všechny soubory webu se načítají z našeho serveru, bez Google Fonts a podobných služeb.",
    h_keep="Jak dlouho data uchováváme",
    keep="Dokud máte uživatelský účet. Když ho smažete, všechna vaše data se z databáze hned odstraní. V zálohách mohou zůstat do konce doby jejich uchování, nejvýš 90 dnů, a pak zmizí i odtud. Zálohy slouží jen k obnově po poruše.",
    h_browser="Co se ukládá ve vašem prohlížeči",
    browser="V úložišti prohlížeče (localStorage) je přihlašovací klíč, váš e-mail pro vyplnění formuláře a zvolený jazyk a motiv. Aplikace je potřebuje ke svému fungování. Reklamní ani analytické cookies nepoužíváme, proto tu není ani lišta se souhlasem.",
    h_rights="Vaše práva",
    rights=[
        "<b>Získat svá data</b>: nabídka „Více“ → „Stáhnout nebo nahrát data“ (Excel nebo CSV).",
        "<b>Opravit je</b>: každý záznam lze v aplikaci upravit.",
        "<b>Smazat všechno</b>: nabídka „Více“ → „Smazat uživatelský účet“. Nelze to vrátit.",
        "<b>Zjistit podrobnosti, vznést námitku nebo omezit zpracování</b>: napište nám{SHORT}.",
        '<b>Podat stížnost</b> u dozorového úřadu: Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="Zabezpečení",
    security="Spojení s webem je šifrované (HTTPS). Hesla se ukládají jen jako hash a přihlášení je chráněné proti hádání: po několika špatných pokusech se dočasně zablokuje. Po změně hesla skončí všechna starší přihlášení na jiných zařízeních.",
    h_age="Věk",
    age="Služba není určená dětem mladším 15 let.",
    h_changes="Změny",
    changes="Pokud se pravidla změní, aktualizujeme tuto stránku i datum nahoře. O podstatných změnách dáme vědět v aplikaci.",
    op_prefix=", který provozuje ",
    contact_prefix=" na ",
)

T["zh"] = dict(
    title="隐私 — 我的钱",
    back="← 我的钱",
    h1="“我的钱”如何处理你的数据",
    updated="自 2026 年 12 月 24 日起生效",
    short_head="简而言之：",
    short=[
        "我们只保存记账所需的信息：电子邮箱、加密后的密码以及你的收支记录。",
        "我们不出售数据，也不提供给广告商。没有广告、没有分析统计、没有跟踪 Cookie。",
        "你可以随时在应用内下载全部数据（Excel/CSV），也可以连同账户一起删除。",
    ],
    h_who="谁对数据负责",
    who1="“我的钱”是一个个人非商业项目{OP}。根据欧盟《通用数据保护条例》（GDPR），它作为数据控制者（správce）对你的数据负责。",
    who2="关于数据的任何问题，请写信至 {LINK}。我们会在 30 天内回复，通常更快。",
    h_data="我们保存哪些数据",
    th_what="内容",
    th_why="用途",
    rows=[
        ("电子邮箱", "用于登录和发送重置密码邮件。"),
        ("密码", "只保存不可逆的哈希值（Argon2id）：包括我们在内，没有人知道你的密码。"),
        ("你的记录：交易、金额、备注、分类、账户、转账、预算、定期付款、目标", "这就是记账本身，没有它应用无法工作。"),
        ("界面语言和主货币", "让导出文件、错误提示和通知使用你的语言和货币。"),
        (
            "Apple Pay / Android 付款（仅当你自己开启自动化时）：金额、商家、卡片名称",
            "用于自动添加交易。卡号不会被发送或保存。",
        ),
        ("自动化个人密钥", "只保存密钥的哈希值和最后使用日期。"),
        (
            "通知订阅（仅当你开启通知时）：你设备的通知服务地址和加密密钥",
            "用于在预算用到 80% 或 100% 时提醒你。关闭通知后即删除。",
        ),
        (
            "IP 地址",
            "仅临时保存在服务器内存中，用于限制密码猜测，不写入数据库。托管商 Render 会在有限时间内保存技术访问日志（IP、时间）。",
        ),
        (
            "向助手提出的问题（如果你使用助手）",
            "问题及回答所需的数据（金额、分类、备注、账户）会传给 Anthropic，由 Claude 模型作答。我们不保存对话，只记录每天的提问次数，用于每日限额。",
        ),
    ],
    note="我们不会索取或保存银行卡号、银行密码或身份证件信息。请不要把它们写进交易备注。",
    h_basis="法律依据",
    basis="我们需要这些数据来提供你选择使用的服务（GDPR 第 6(1)(b) 条：履行合同）。除此之外我们不做任何其他用途。",
    h_access="还有谁能访问",
    access="只有网站运行所必需的技术服务商。他们代表我们处理数据，不会用于自己的目的：",
    vendors=[
        "<b>Render Services, Inc.</b>（美国）：网站托管；服务器位于德国法兰克福。",
        "<b>Neon, Inc.</b>（美国）：保存你记录的 PostgreSQL 数据库；数据库服务器位于德国法兰克福（AWS）。",
        "<b>GitHub, Inc.</b>（美国）：项目代码仓库；同时保存每周一次、用密码加密（AES-256）的数据库备份，最多 90 天。",
        "<b>Google</b>（Gmail）：仅在你申请时发送“重置密码”邮件。",
        "<b>Apple、Google 或 Mozilla</b>：如果你开启了通知，它们是你手机或浏览器的通知服务，负责投递包含分类名称和金额的加密消息。",
        "<b>Anthropic, PBC</b>（美国）：“问问你的钱”助手所用的 Claude 模型；只在你提问时接收问题和回答所需的数据，不用于训练模型。",
    ],
    access2="存放你数据的服务器位于欧盟，但服务商是美国公司，因此其员工和支持部门可能从欧盟以外访问这些数据。我们从捷克国家银行网站下载汇率，不会向其发送你的任何数据。字体和网站文件都从我们自己的服务器加载，不使用 Google Fonts 等服务。",
    h_keep="保存多久",
    keep="只要你的账户存在。删除账户后，你的所有数据会立即从数据库中删除。它们可能仍保留在备份中，直到备份过期（最多 90 天），之后也会消失。备份只用于故障恢复。",
    h_browser="你的浏览器中保存了什么",
    browser="浏览器存储（localStorage）中保存：登录密钥、用于自动填写表单的邮箱、所选语言和主题。这些是应用运行所必需的；没有广告或统计 Cookie，因此也没有同意弹窗。",
    h_rights="你的权利",
    rights=[
        "<b>获取你的数据</b>：“更多”菜单 → “下载或上传数据”（Excel 或 CSV）。",
        "<b>更正</b>：任何记录都可以在应用中修改。",
        "<b>全部删除</b>：“更多”菜单 → “删除账户”。此操作不可撤销。",
        "<b>了解详情、提出异议或限制处理</b>：请写信给我们{SHORT}。",
        '<b>投诉</b>至监管机构：Úřad pro ochranu osobních údajů，<a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>。',
    ],
    h_security="安全",
    security="与网站的连接经过加密（HTTPS）。密码只以哈希形式保存，登录有防猜测保护：多次输错后会暂时锁定。修改密码后，其他设备上的旧登录会全部失效。",
    h_age="年龄",
    age="本服务不面向 15 岁以下的儿童。",
    h_changes="变更",
    changes="如果规则发生变化，我们会更新本页面和顶部日期。重大变更会在应用内通知。",
    op_prefix="，由 ",
    contact_prefix="：",
)

T["es"] = dict(
    title="Privacidad — Mi dinero",
    back="← Mi dinero",
    h1="Cómo trata Mi dinero tus datos",
    updated="Vigente desde el 24 de diciembre de 2026",
    short_head="En resumen:",
    short=[
        "Solo guardamos lo necesario para que funcione la app: tu email, tu contraseña cifrada y tus registros de dinero.",
        "No vendemos datos ni los compartimos con anunciantes. Sin publicidad, sin analítica, sin cookies de seguimiento.",
        "Puedes descargar todos tus datos (Excel/CSV) y borrarlos junto con tu cuenta en cualquier momento, desde la app.",
    ],
    h_who="Quién es responsable de los datos",
    who1="Mi dinero es un proyecto personal sin ánimo de lucro{OP}. Es responsable de tus datos como responsable del tratamiento (správce) según el Reglamento General de Protección de Datos de la UE (RGPD).",
    who2="Para cualquier pregunta sobre tus datos, escribe a {LINK}. Respondemos en un plazo de 30 días, normalmente antes.",
    h_data="Qué datos guardamos",
    th_what="Qué",
    th_why="Para qué",
    rows=[
        ("Email", "Para iniciar sesión y enviar el correo de restablecer contraseña."),
        ("Contraseña", "Solo como hash irreversible (Argon2id): nadie conoce la contraseña, tampoco nosotros."),
        (
            "Tus registros: operaciones, importes, notas, categorías, cuentas, transferencias, presupuestos, pagos recurrentes, metas",
            "Es la contabilidad en sí; sin ellos la app no funciona.",
        ),
        (
            "Idioma de la interfaz y moneda principal",
            "Para que las exportaciones, los mensajes de error y las notificaciones lleguen en tu idioma y tu moneda.",
        ),
        (
            "Pagos de Apple Pay / Android, si activaste tú la automatización: importe, comercio, nombre de la tarjeta",
            "Para que la operación se añada sola. El número de tarjeta nunca se envía ni se guarda.",
        ),
        ("Claves personales para automatizaciones", "Solo el hash de la clave y la fecha de su último uso."),
        (
            "Suscripción a notificaciones, si las activaste: la dirección del servicio de notificaciones de tu dispositivo y las claves de cifrado",
            "Para avisarte cuando se gasta el 80 % o el 100 % del límite de un presupuesto. Se borra al desactivar las notificaciones.",
        ),
        (
            "Dirección IP",
            "Temporalmente y solo en la memoria del servidor, para limitar los intentos de adivinar contraseñas. No se guarda en la base de datos. El proveedor Render conserva sus registros técnicos (IP, hora) durante un tiempo limitado.",
        ),
        (
            "Preguntas al asistente, si lo usas",
            "La pregunta y los datos necesarios para responderla (importes, categorías, comentarios, cuentas) se envían a Anthropic para que el modelo Claude responda. No guardamos la conversación, solo el número de preguntas al día, para el límite diario.",
        ),
    ],
    note="No pedimos ni guardamos números de tarjeta, contraseñas bancarias ni documentos de identidad. Por favor, no los escribas en las notas de las operaciones.",
    h_basis="Base legal",
    basis="Necesitamos los datos para prestarte el servicio que decidiste usar (artículo 6(1)(b) del RGPD, ejecución de un contrato). No hacemos nada más con ellos.",
    h_access="Quién más tiene acceso",
    access="Solo proveedores técnicos sin los que el sitio no puede funcionar. Tratan los datos por encargo nuestro y no los usan para sus propios fines:",
    vendors=[
        "<b>Render Services, Inc.</b> (EE. UU.): alojamiento del sitio; el servidor está en Fráncfort (Alemania).",
        "<b>Neon, Inc.</b> (EE. UU.): la base de datos PostgreSQL con tus registros; el servidor está en Fráncfort (Alemania, AWS).",
        "<b>GitHub, Inc.</b> (EE. UU.): el código del proyecto; también guarda copias de seguridad semanales de la base de datos, cifradas con contraseña (AES-256), durante 90 días como máximo.",
        "<b>Google</b> (Gmail): solo para enviar correos de «Restablecer contraseña» cuando los pides.",
        "<b>Apple, Google o Mozilla</b>: el servicio de notificaciones de tu teléfono o navegador, si activaste las notificaciones. Entregan un mensaje cifrado con el nombre de la categoría y los importes.",
        "<b>Anthropic, PBC</b> (EE. UU.): el modelo Claude del asistente «Pregunta por tu dinero»; recibe la pregunta y los datos necesarios para responderla solo cuando preguntas. No los usa para entrenar sus modelos.",
    ],
    access2="Los servidores con tus datos están en la UE, pero los proveedores son empresas de EE. UU., por lo que su personal y sus servicios de soporte pueden acceder a ellos desde fuera de la UE. Descargamos los tipos de cambio del sitio del Banco Nacional Checo; no se envía allí ningún dato tuyo. Las fuentes y todos los archivos del sitio se cargan desde nuestro servidor, sin Google Fonts ni servicios parecidos.",
    h_keep="Cuánto tiempo los guardamos",
    keep="Mientras tengas una cuenta. Al borrar la cuenta, todos tus datos se eliminan de la base de datos al instante. Pueden quedar en las copias de seguridad hasta que caduquen, como máximo 90 días, y después desaparecen también allí. Las copias solo se usan para recuperarse de un fallo.",
    h_browser="Qué se guarda en tu navegador",
    browser="En el almacenamiento del navegador (localStorage): tu clave de acceso, tu email para rellenar el formulario y el idioma y el tema elegidos. La app los necesita para funcionar; no hay cookies de publicidad ni de analítica, así que tampoco hay banner de consentimiento.",
    h_rights="Tus derechos",
    rights=[
        "<b>Obtener tus datos</b>: menú «Más» → «Descargar o subir datos» (Excel o CSV).",
        "<b>Corregirlos</b>: cualquier registro se puede editar en la app.",
        "<b>Borrarlo todo</b>: menú «Más» → «Eliminar cuenta». No se puede deshacer.",
        "<b>Pedir información, oponerte o limitar el tratamiento</b>: escríbenos{SHORT}.",
        '<b>Reclamar</b> ante la autoridad de control: Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="Seguridad",
    security="La conexión con el sitio está cifrada (HTTPS). Las contraseñas solo se guardan como hash y el acceso está protegido contra intentos de adivinarlas: tras varios intentos fallidos se bloquea un tiempo. Al cambiar la contraseña, se cierran todas las sesiones antiguas en otros dispositivos.",
    h_age="Edad",
    age="El servicio no está pensado para menores de 15 años.",
    h_changes="Cambios",
    changes="Si estas reglas cambian, actualizaremos esta página y la fecha de arriba. Avisaremos de los cambios importantes en la app.",
    op_prefix=", gestionado por ",
    contact_prefix=" en ",
)

T["hi"] = dict(
    title="गोपनीयता — मेरा पैसा",
    back="← मेरा पैसा",
    h1="“मेरा पैसा” आपके डेटा को कैसे संभालता है",
    updated="24 दिसंबर 2026 से लागू",
    short_head="संक्षेप में:",
    short=[
        "हम केवल वही रखते हैं जो ऐप के काम के लिए ज़रूरी है: आपका ईमेल, एन्क्रिप्टेड पासवर्ड और आपके पैसों के रिकॉर्ड।",
        "हम डेटा बेचते नहीं और विज्ञापनदाताओं को नहीं देते। न विज्ञापन, न एनालिटिक्स, न ट्रैकिंग कुकी।",
        "आप कभी भी ऐप में ही अपना सारा डेटा (Excel/CSV) डाउनलोड कर सकते हैं और खाते के साथ उसे मिटा सकते हैं।",
    ],
    h_who="डेटा के लिए कौन ज़िम्मेदार है",
    who1="“मेरा पैसा” एक निजी गैर-व्यावसायिक प्रोजेक्ट है{OP}। यूरोपीय संघ के सामान्य डेटा संरक्षण विनियम (GDPR) के तहत यह आपके डेटा के नियंत्रक (správce) के रूप में ज़िम्मेदार है।",
    who2="डेटा से जुड़े किसी भी सवाल के लिए {LINK} पर लिखें। हम 30 दिनों के भीतर, अक्सर उससे पहले, जवाब देते हैं।",
    h_data="हम कौन-सा डेटा रखते हैं",
    th_what="क्या",
    th_why="क्यों",
    rows=[
        ("ईमेल", "खाते में लॉगिन और पासवर्ड रीसेट ईमेल भेजने के लिए।"),
        ("पासवर्ड", "केवल अपरिवर्तनीय हैश (Argon2id) के रूप में: पासवर्ड कोई नहीं जानता, हम भी नहीं।"),
        (
            "आपके रिकॉर्ड: लेन-देन, राशियाँ, टिप्पणियाँ, श्रेणियाँ, खाते, ट्रांसफ़र, बजट, नियमित भुगतान, लक्ष्य",
            "यही हिसाब-किताब है; इसके बिना ऐप काम नहीं करता।",
        ),
        ("इंटरफ़ेस की भाषा और मुख्य मुद्रा", "ताकि एक्सपोर्ट, त्रुटि संदेश और सूचनाएँ आपकी भाषा और मुद्रा में हों।"),
        (
            "Apple Pay / Android भुगतान, अगर आपने स्वयं ऑटोमेशन चालू किया है: राशि, दुकान, कार्ड का नाम",
            "ताकि लेन-देन अपने-आप जुड़ जाए। कार्ड नंबर न भेजा जाता है, न रखा जाता है।",
        ),
        ("ऑटोमेशन के लिए निजी कुंजियाँ", "केवल कुंजी का हैश और अंतिम उपयोग की तारीख।"),
        (
            "सूचनाओं की सदस्यता, अगर आपने सूचनाएँ चालू की हैं: आपके डिवाइस की सूचना सेवा का पता और एन्क्रिप्शन कुंजियाँ",
            "यह बताने के लिए कि बजट सीमा का 80% या 100% खर्च हो गया है। सूचनाएँ बंद करने पर हटा दिया जाता है।",
        ),
        (
            "IP पता",
            "अस्थायी रूप से, केवल सर्वर की मेमोरी में, पासवर्ड अनुमान लगाने को सीमित करने के लिए। डेटाबेस में नहीं लिखा जाता। होस्टिंग Render सीमित समय तक अपने तकनीकी लॉग (IP, समय) रखता है।",
        ),
        (
            "सहायक से पूछे गए सवाल, अगर आप उसका इस्तेमाल करते हैं",
            "सवाल और जवाब के लिए ज़रूरी डेटा (रकम, श्रेणियाँ, टिप्पणियाँ, खाते) Anthropic को भेजा जाता है ताकि Claude मॉडल जवाब दे सके। हम बातचीत नहीं रखते — दैनिक सीमा के लिए सिर्फ़ रोज़ के सवालों की गिनती।",
        ),
    ],
    note="हम कार्ड नंबर, बैंक पासवर्ड या पहचान पत्र का विवरण न माँगते हैं, न रखते हैं। कृपया इन्हें लेन-देन की टिप्पणियों में न लिखें।",
    h_basis="कानूनी आधार",
    basis="आपके चुने हुए सेवा को देने के लिए डेटा ज़रूरी है (GDPR अनुच्छेद 6(1)(b), अनुबंध का पालन)। इसके अलावा हम डेटा के साथ कुछ नहीं करते।",
    h_access="और किसके पास पहुँच है",
    access="केवल तकनीकी सेवा-प्रदाता, जिनके बिना साइट नहीं चल सकती। वे हमारी ओर से डेटा संसाधित करते हैं और अपने उद्देश्यों के लिए उसका उपयोग नहीं करते:",
    vendors=[
        "<b>Render Services, Inc.</b> (अमेरिका): साइट होस्टिंग; सर्वर फ़्रैंकफ़र्ट (जर्मनी) में है।",
        "<b>Neon, Inc.</b> (अमेरिका): आपके रिकॉर्ड वाला PostgreSQL डेटाबेस; डेटाबेस सर्वर फ़्रैंकफ़र्ट (जर्मनी, AWS) में है।",
        "<b>GitHub, Inc.</b> (अमेरिका): प्रोजेक्ट का कोड; वहीं डेटाबेस के साप्ताहिक बैकअप पासवर्ड से एन्क्रिप्ट (AES-256) करके अधिकतम 90 दिनों तक रखे जाते हैं।",
        "<b>Google</b> (Gmail): केवल आपके अनुरोध पर “पासवर्ड रीसेट” ईमेल भेजने के लिए।",
        "<b>Apple, Google या Mozilla</b>: अगर आपने सूचनाएँ चालू की हैं, तो आपके फ़ोन या ब्राउज़र की सूचना सेवा। वे श्रेणी के नाम और राशियों वाला एन्क्रिप्टेड संदेश पहुँचाती हैं।",
        "<b>Anthropic, PBC</b> (अमेरिका): “अपने पैसों के बारे में पूछें” सहायक का Claude मॉडल; सवाल और ज़रूरी डेटा सिर्फ़ तब पाता है जब आप पूछते हैं। इसका इस्तेमाल मॉडल सिखाने के लिए नहीं करता।",
    ],
    access2="आपके डेटा वाले सर्वर यूरोपीय संघ में हैं, लेकिन सेवा-प्रदाता अमेरिकी कंपनियाँ हैं, इसलिए उनके कर्मचारी और सहायता सेवाएँ यूरोपीय संघ के बाहर से भी पहुँच सकती हैं। विनिमय दरें हम चेक नेशनल बैंक की वेबसाइट से लेते हैं; वहाँ आपका कोई डेटा नहीं भेजा जाता। फ़ॉन्ट और साइट की सभी फ़ाइलें हमारे अपने सर्वर से लोड होती हैं, Google Fonts या ऐसी सेवाओं के बिना।",
    h_keep="कितने समय तक रखते हैं",
    keep="जब तक आपका खाता है। खाता मिटाने पर आपका सारा डेटा तुरंत डेटाबेस से हट जाता है। बैकअप में वह उनकी अवधि समाप्त होने तक (अधिकतम 90 दिन) रह सकता है, फिर वहाँ से भी मिट जाता है। बैकअप केवल किसी खराबी के बाद बहाली के लिए उपयोग होते हैं।",
    h_browser="आपके ब्राउज़र में क्या रखा जाता है",
    browser="ब्राउज़र के स्टोरेज (localStorage) में: लॉगिन कुंजी, फ़ॉर्म भरने के लिए आपका ईमेल, चुनी गई भाषा और थीम। ऐप को इनकी ज़रूरत है; विज्ञापन या एनालिटिक्स कुकी नहीं हैं, इसलिए सहमति बैनर भी नहीं है।",
    h_rights="आपके अधिकार",
    rights=[
        "<b>अपना डेटा पाएँ</b>: “और” मेनू → “डेटा डाउनलोड या अपलोड करें” (Excel या CSV)।",
        "<b>सुधारें</b>: कोई भी रिकॉर्ड ऐप में बदला जा सकता है।",
        "<b>सब कुछ मिटाएँ</b>: “और” मेनू → “खाता हटाएँ”। इसे वापस नहीं किया जा सकता।",
        "<b>जानकारी माँगें, आपत्ति करें या प्रसंस्करण सीमित करें</b>: हमें लिखें{SHORT}।",
        '<b>शिकायत करें</b> निगरानी प्राधिकरण से: Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>।',
    ],
    h_security="सुरक्षा",
    security="साइट से कनेक्शन एन्क्रिप्टेड है (HTTPS)। पासवर्ड केवल हैश के रूप में रखे जाते हैं, और लॉगिन अनुमान लगाने से सुरक्षित है: कई गलत प्रयासों के बाद कुछ समय के लिए रुक जाता है। पासवर्ड बदलने पर अन्य डिवाइसों के सभी पुराने लॉगिन बंद हो जाते हैं।",
    h_age="आयु",
    age="यह सेवा 15 वर्ष से कम आयु के बच्चों के लिए नहीं है।",
    h_changes="बदलाव",
    changes="नियम बदलने पर हम यह पेज और ऊपर की तारीख अपडेट करेंगे। महत्वपूर्ण बदलावों की सूचना ऐप में देंगे।",
    op_prefix=", जिसे चलाते हैं ",
    contact_prefix=" पर ",
)

T["fr"] = dict(
    title="Confidentialité — Mon argent",
    back="← Mon argent",
    h1="Comment Mon argent traite vos données",
    updated="En vigueur depuis le 24 décembre 2026",
    short_head="En bref :",
    short=[
        "Nous ne conservons que le nécessaire au fonctionnement de l’app : votre e-mail, votre mot de passe sous forme chiffrée et vos opérations.",
        "Nous ne vendons pas vos données et ne les transmettons pas aux annonceurs. Ni publicité, ni statistiques, ni cookies de suivi.",
        "Vous pouvez à tout moment télécharger toutes vos données (Excel/CSV) et les supprimer avec votre compte, directement dans l’app.",
    ],
    h_who="Qui est responsable des données",
    who1="Mon argent est un projet personnel non commercial{OP}. Il est responsable de vos données en tant que responsable du traitement (správce) au sens du Règlement général sur la protection des données de l’UE (RGPD).",
    who2="Pour toute question sur vos données, écrivez à {LINK}. Nous répondons sous 30 jours, souvent plus vite.",
    h_data="Quelles données nous conservons",
    th_what="Quoi",
    th_why="Pourquoi",
    rows=[
        ("E-mail", "Pour la connexion et l’e-mail de réinitialisation du mot de passe."),
        (
            "Mot de passe",
            "Uniquement sous forme de hachage irréversible (Argon2id) : personne ne connaît votre mot de passe, nous non plus.",
        ),
        (
            "Vos données : opérations, montants, notes, catégories, comptes, virements, budgets, paiements récurrents, objectifs",
            "C’est la comptabilité elle-même ; sans elles l’app ne fonctionne pas.",
        ),
        (
            "Langue de l’interface et devise principale",
            "Pour que les exports, les messages d’erreur et les notifications soient dans votre langue et votre devise.",
        ),
        (
            "Paiements Apple Pay / Android, si vous avez activé l’automatisation vous-même : montant, commerçant, nom de la carte",
            "Pour ajouter l’opération automatiquement. Le numéro de carte n’est jamais transmis ni conservé.",
        ),
        (
            "Clés personnelles pour les automatisations",
            "Uniquement le hachage de la clé et la date de dernière utilisation.",
        ),
        (
            "Abonnement aux notifications, si vous les avez activées : l’adresse du service de notifications de votre appareil et des clés de chiffrement",
            "Pour vous prévenir quand 80 % ou 100 % du plafond d’un budget est dépensé. Supprimé quand vous désactivez les notifications.",
        ),
        (
            "Adresse IP",
            "Temporairement, uniquement dans la mémoire du serveur, pour limiter les tentatives de deviner les mots de passe. Jamais enregistrée en base. L’hébergeur Render conserve ses propres journaux techniques (IP, heure) pendant une durée limitée.",
        ),
        (
            "Questions posées à l’assistant, si vous l’utilisez",
            "La question et les données nécessaires pour y répondre (montants, catégories, commentaires, comptes) sont transmises à Anthropic pour que le modèle Claude réponde. Nous ne conservons pas la conversation, seulement le nombre de questions par jour, pour la limite quotidienne.",
        ),
    ],
    note="Nous ne demandons ni ne conservons de numéros de carte, de mots de passe bancaires ou de pièces d’identité. Merci de ne pas les écrire dans les notes des opérations.",
    h_basis="Base juridique",
    basis="Les données sont nécessaires pour vous fournir le service que vous avez choisi d’utiliser (article 6, paragraphe 1, point b du RGPD : exécution d’un contrat). Nous n’en faisons rien d’autre.",
    h_access="Qui d’autre y a accès",
    access="Uniquement les prestataires techniques sans lesquels le site ne peut pas fonctionner. Ils traitent les données pour notre compte et ne les utilisent pas à leurs propres fins :",
    vendors=[
        "<b>Render Services, Inc.</b> (États-Unis) : hébergement du site ; le serveur se trouve à Francfort (Allemagne).",
        "<b>Neon, Inc.</b> (États-Unis) : la base de données PostgreSQL contenant vos données ; le serveur se trouve à Francfort (Allemagne, AWS).",
        "<b>GitHub, Inc.</b> (États-Unis) : le code du projet ; il conserve aussi des sauvegardes hebdomadaires de la base, chiffrées par mot de passe (AES-256), pendant 90 jours au plus.",
        "<b>Google</b> (Gmail) : uniquement pour envoyer les e-mails « Réinitialiser le mot de passe » à votre demande.",
        "<b>Apple, Google ou Mozilla</b> : le service de notifications de votre téléphone ou navigateur, si vous avez activé les notifications. Ils remettent un message chiffré contenant le nom de la catégorie et les montants.",
        "<b>Anthropic, PBC</b> (États-Unis) : le modèle Claude de l’assistant « Questions sur votre argent » ; il reçoit la question et les données nécessaires uniquement quand vous posez une question. Il ne les utilise pas pour entraîner ses modèles.",
    ],
    access2="Les serveurs contenant vos données sont dans l’UE, mais les prestataires sont des sociétés américaines : leur personnel et leurs services d’assistance peuvent donc y accéder depuis l’extérieur de l’UE. Nous téléchargeons les taux de change sur le site de la Banque nationale tchèque ; aucune de vos données n’y est envoyée. Les polices et tous les fichiers du site sont chargés depuis notre propre serveur, sans Google Fonts ni service similaire.",
    h_keep="Durée de conservation",
    keep="Tant que vous avez un compte. Quand vous le supprimez, toutes vos données sont immédiatement effacées de la base. Elles peuvent subsister dans les sauvegardes jusqu’à leur expiration, 90 jours au plus, puis disparaissent aussi. Les sauvegardes servent uniquement à la reprise après une panne.",
    h_browser="Ce qui est stocké dans votre navigateur",
    browser="Dans le stockage du navigateur (localStorage) : votre clé de connexion, votre e-mail pour pré-remplir le formulaire, la langue et le thème choisis. L’app en a besoin pour fonctionner ; il n’y a ni cookies publicitaires ni cookies de statistiques, donc pas de bannière de consentement.",
    h_rights="Vos droits",
    rights=[
        "<b>Obtenir vos données</b> : menu « Plus » → « Télécharger ou importer des données » (Excel ou CSV).",
        "<b>Les rectifier</b> : toute donnée peut être modifiée dans l’app.",
        "<b>Tout supprimer</b> : menu « Plus » → « Supprimer le compte ». C’est irréversible.",
        "<b>Demander des précisions, vous opposer ou limiter le traitement</b> : écrivez-nous{SHORT}.",
        '<b>Porter plainte</b> auprès de l’autorité de contrôle : Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="Sécurité",
    security="La connexion au site est chiffrée (HTTPS). Les mots de passe ne sont conservés que sous forme de hachage et la connexion est protégée contre les tentatives répétées : après plusieurs échecs, elle est bloquée un moment. Après un changement de mot de passe, toutes les anciennes connexions sur les autres appareils sont fermées.",
    h_age="Âge",
    age="Le service n’est pas destiné aux enfants de moins de 15 ans.",
    h_changes="Modifications",
    changes="Si ces règles changent, nous mettrons à jour cette page et la date en haut. Nous annoncerons les changements importants dans l’app.",
    op_prefix=", géré par ",
    contact_prefix=" à ",
)

T["ar"] = dict(
    title="الخصوصية — أموالي",
    back="→ أموالي",
    h1="كيف يتعامل «أموالي» مع بياناتك",
    updated="سارية اعتبارًا من 24 ديسمبر 2026",
    short_head="باختصار:",
    short=[
        "نحتفظ فقط بما يلزم لعمل التطبيق: بريدك الإلكتروني، وكلمة المرور بصيغة مشفّرة، وسجلات أموالك.",
        "لا نبيع البيانات ولا نشاركها مع المعلنين. لا إعلانات، ولا تحليلات، ولا ملفات تعريف ارتباط للتتبّع.",
        "يمكنك في أي وقت تنزيل جميع بياناتك (Excel/CSV) وحذفها مع حسابك من داخل التطبيق.",
    ],
    h_who="من المسؤول عن البيانات",
    who1="«أموالي» مشروع شخصي غير تجاري{OP}. وهو مسؤول عن بياناتك بصفته المتحكّم بها (správce) وفق اللائحة العامة لحماية البيانات في الاتحاد الأوروبي (GDPR).",
    who2="لأي سؤال عن بياناتك، راسلنا على {LINK}. نردّ خلال 30 يومًا، وغالبًا أسرع.",
    h_data="ما البيانات التي نحتفظ بها",
    th_what="ماذا",
    th_why="لماذا",
    rows=[
        ("البريد الإلكتروني", "لتسجيل الدخول وإرسال رسالة إعادة تعيين كلمة المرور."),
        ("كلمة المرور", "فقط كتجزئة لا يمكن عكسها (Argon2id): لا أحد يعرف كلمة المرور، ولا نحن."),
        (
            "سجلاتك: العمليات، والمبالغ، والملاحظات، والفئات، والحسابات، والتحويلات، والميزانيات، والمدفوعات المتكررة، والأهداف",
            "هذه هي المحاسبة نفسها؛ ولا يعمل التطبيق بدونها.",
        ),
        ("لغة الواجهة والعملة الرئيسية", "لتصلك الملفات المصدّرة ورسائل الأخطاء والإشعارات بلغتك وعملتك."),
        (
            "مدفوعات Apple Pay / Android إذا فعّلت الأتمتة بنفسك: المبلغ، والمتجر، واسم البطاقة",
            "لإضافة العملية تلقائيًا. رقم البطاقة لا يُرسل ولا يُخزَّن.",
        ),
        ("المفاتيح الشخصية للأتمتة", "تجزئة المفتاح وتاريخ آخر استخدام فقط."),
        (
            "الاشتراك في الإشعارات إذا فعّلتها: عنوان خدمة الإشعارات في جهازك ومفاتيح التشفير",
            "لإبلاغك عند إنفاق 80٪ أو 100٪ من حد الميزانية. يُحذف عند إيقاف الإشعارات.",
        ),
        (
            "عنوان IP",
            "مؤقتًا وفي ذاكرة الخادم فقط، للحدّ من محاولات تخمين كلمات المرور. لا يُكتب في قاعدة البيانات. تحتفظ شركة الاستضافة Render بسجلاتها التقنية (IP، الوقت) لمدة محدودة.",
        ),
        (
            "الأسئلة الموجهة إلى المساعد، إن كنت تستخدمه",
            "يُرسَل السؤال والبيانات اللازمة للإجابة (المبالغ والفئات والملاحظات والحسابات) إلى Anthropic ليجيب نموذج Claude. لا نحتفظ بالمحادثة، بل بعدد الأسئلة في اليوم فقط من أجل الحد اليومي.",
        ),
    ],
    note="لا نطلب ولا نخزّن أرقام البطاقات أو كلمات مرور البنوك أو بيانات الهوية. من فضلك لا تكتبها في ملاحظات العمليات.",
    h_basis="الأساس القانوني",
    basis="نحتاج البيانات لتقديم الخدمة التي اخترت استخدامها (المادة 6(1)(ب) من اللائحة العامة لحماية البيانات: تنفيذ عقد). ولا نفعل بها شيئًا آخر.",
    h_access="من يمكنه الوصول إليها أيضًا",
    access="فقط مزوّدو الخدمات التقنية الذين لا يعمل الموقع بدونهم. يعالجون البيانات نيابةً عنا ولا يستخدمونها لأغراضهم الخاصة:",
    vendors=[
        "<b>Render Services, Inc.</b> (الولايات المتحدة): استضافة الموقع؛ الخادم في فرانكفورت (ألمانيا).",
        "<b>Neon, Inc.</b> (الولايات المتحدة): قاعدة بيانات PostgreSQL التي تحفظ سجلاتك؛ خادمها في فرانكفورت (ألمانيا، AWS).",
        "<b>GitHub, Inc.</b> (الولايات المتحدة): شيفرة المشروع؛ وتُحفظ هناك أيضًا نسخ احتياطية أسبوعية من قاعدة البيانات مشفّرة بكلمة مرور (AES-256) لمدة لا تتجاوز 90 يومًا.",
        "<b>Google</b> (Gmail): فقط لإرسال رسائل «إعادة تعيين كلمة المرور» عند طلبك.",
        "<b>Apple أو Google أو Mozilla</b>: خدمة الإشعارات في هاتفك أو متصفحك، إذا فعّلت الإشعارات. تسلّم رسالة مشفّرة فيها اسم الفئة والمبالغ.",
        "<b>Anthropic, PBC</b> (الولايات المتحدة): نموذج Claude الذي يعمل به مساعد «اسأل عن أموالك»؛ يتلقى السؤال والبيانات اللازمة فقط عندما تسأل، ولا يستخدمها لتدريب نماذجه.",
    ],
    access2="الخوادم التي تحفظ بياناتك موجودة في الاتحاد الأوروبي، لكن المزوّدين شركات أمريكية، لذا قد يصل إليها موظفوها وخدمات الدعم لديها من خارج الاتحاد الأوروبي. نحمّل أسعار الصرف من موقع البنك الوطني التشيكي، ولا تُرسل إليه أي من بياناتك. تُحمَّل الخطوط وجميع ملفات الموقع من خادمنا، دون Google Fonts أو خدمات مشابهة.",
    h_keep="مدة الاحتفاظ",
    keep="ما دام لديك حساب. عند حذف الحساب تُحذف جميع بياناتك من قاعدة البيانات فورًا. قد تبقى في النسخ الاحتياطية حتى انتهاء مدتها، 90 يومًا كحد أقصى، ثم تختفي منها أيضًا. لا تُستخدم النسخ الاحتياطية إلا للاستعادة بعد عطل.",
    h_browser="ما يُخزَّن في متصفحك",
    browser="في تخزين المتصفح (localStorage): مفتاح الدخول، وبريدك لتعبئة النموذج، واللغة والمظهر المختاران. يحتاجها التطبيق ليعمل؛ لا توجد ملفات تعريف ارتباط للإعلانات أو التحليلات، ولذلك لا توجد لافتة موافقة أيضًا.",
    h_rights="حقوقك",
    rights=[
        "<b>الحصول على بياناتك</b>: قائمة «المزيد» ← «تنزيل البيانات أو رفعها» (Excel أو CSV).",
        "<b>تصحيحها</b>: يمكن تعديل أي سجل في التطبيق.",
        "<b>حذف كل شيء</b>: قائمة «المزيد» ← «حذف الحساب». لا يمكن التراجع عن ذلك.",
        "<b>طلب التفاصيل أو الاعتراض أو تقييد المعالجة</b>: راسلنا{SHORT}.",
        '<b>تقديم شكوى</b> إلى السلطة الرقابية: Úřad pro ochranu osobních údajů، <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="الأمان",
    security="الاتصال بالموقع مشفّر (HTTPS). تُحفظ كلمات المرور كتجزئات فقط، وتسجيل الدخول محميّ من التخمين: بعد عدة محاولات خاطئة يُحظر مؤقتًا. بعد تغيير كلمة المرور تُغلق كل جلسات الدخول القديمة على الأجهزة الأخرى.",
    h_age="العمر",
    age="الخدمة غير مخصّصة للأطفال دون 15 عامًا.",
    h_changes="التغييرات",
    changes="إذا تغيّرت هذه القواعد فسنحدّث هذه الصفحة والتاريخ في أعلاها. وسنعلن عن التغييرات المهمة داخل التطبيق.",
    op_prefix="، يديره ",
    contact_prefix=" على ",
)

T["pt"] = dict(
    title="Privacidade — Meu dinheiro",
    back="← Meu dinheiro",
    h1="Como o Meu dinheiro trata seus dados",
    updated="Em vigor desde 24 de dezembro de 2026",
    short_head="Em resumo:",
    short=[
        "Guardamos apenas o necessário para o app funcionar: seu e-mail, sua senha criptografada e seus registros financeiros.",
        "Não vendemos dados nem os compartilhamos com anunciantes. Sem anúncios, sem análises, sem cookies de rastreamento.",
        "Você pode baixar todos os seus dados (Excel/CSV) e apagá-los junto com a conta a qualquer momento, no próprio app.",
    ],
    h_who="Quem é responsável pelos dados",
    who1="O Meu dinheiro é um projeto pessoal sem fins comerciais{OP}. Ele é responsável pelos seus dados como controlador (správce) nos termos do Regulamento Geral sobre a Proteção de Dados da UE (RGPD).",
    who2="Para qualquer dúvida sobre seus dados, escreva para {LINK}. Respondemos em até 30 dias, geralmente antes.",
    h_data="Quais dados guardamos",
    th_what="O quê",
    th_why="Para quê",
    rows=[
        ("E-mail", "Para entrar na conta e enviar o e-mail de redefinição de senha."),
        ("Senha", "Somente como hash irreversível (Argon2id): ninguém conhece a senha, nem nós."),
        (
            "Seus registros: transações, valores, notas, categorias, contas, transferências, orçamentos, pagamentos recorrentes, metas",
            "É a própria contabilidade; sem eles o app não funciona.",
        ),
        (
            "Idioma da interface e moeda principal",
            "Para que exportações, mensagens de erro e notificações venham no seu idioma e na sua moeda.",
        ),
        (
            "Pagamentos Apple Pay / Android, se você mesmo ativou a automação: valor, loja, nome do cartão",
            "Para que a transação seja adicionada sozinha. O número do cartão nunca é enviado nem guardado.",
        ),
        ("Chaves pessoais para automações", "Somente o hash da chave e a data do último uso."),
        (
            "Assinatura de notificações, se você as ativou: o endereço do serviço de notificações do seu dispositivo e chaves de criptografia",
            "Para avisar quando 80% ou 100% do limite de um orçamento for gasto. Apagada quando você desativa as notificações.",
        ),
        (
            "Endereço IP",
            "Temporariamente e apenas na memória do servidor, para limitar tentativas de adivinhar senhas. Nunca é gravado no banco de dados. A hospedagem Render mantém seus próprios registros técnicos (IP, hora) por tempo limitado.",
        ),
        (
            "Perguntas ao assistente, se você o usar",
            "A pergunta e os dados necessários para respondê-la (valores, categorias, comentários, contas) são enviados à Anthropic para que o modelo Claude responda. Não guardamos a conversa, apenas o número de perguntas por dia, para o limite diário.",
        ),
    ],
    note="Não pedimos nem guardamos números de cartão, senhas bancárias ou documentos de identidade. Por favor, não os escreva nas notas das transações.",
    h_basis="Base legal",
    basis="Precisamos dos dados para prestar o serviço que você escolheu usar (artigo 6(1)(b) do RGPD, execução de contrato). Não fazemos nada além disso com eles.",
    h_access="Quem mais tem acesso",
    access="Apenas fornecedores técnicos sem os quais o site não funciona. Eles tratam os dados em nosso nome e não os usam para fins próprios:",
    vendors=[
        "<b>Render Services, Inc.</b> (EUA): hospedagem do site; o servidor fica em Frankfurt (Alemanha).",
        "<b>Neon, Inc.</b> (EUA): o banco de dados PostgreSQL com seus registros; o servidor fica em Frankfurt (Alemanha, AWS).",
        "<b>GitHub, Inc.</b> (EUA): o código do projeto; também guarda cópias de segurança semanais do banco de dados, criptografadas com senha (AES-256), por até 90 dias.",
        "<b>Google</b> (Gmail): somente para enviar e-mails de “Redefinir senha” quando você pede.",
        "<b>Apple, Google ou Mozilla</b>: o serviço de notificações do seu celular ou navegador, se você ativou as notificações. Eles entregam uma mensagem criptografada com o nome da categoria e os valores.",
        "<b>Anthropic, PBC</b> (EUA): o modelo Claude do assistente “Pergunte sobre o seu dinheiro”; recebe a pergunta e os dados necessários só quando você pergunta. Não os usa para treinar seus modelos.",
    ],
    access2="Os servidores com seus dados ficam na UE, mas os fornecedores são empresas dos EUA, por isso suas equipes e serviços de suporte podem acessá-los de fora da UE. Baixamos as taxas de câmbio do site do Banco Nacional Tcheco; nenhum dado seu é enviado para lá. As fontes e todos os arquivos do site são carregados do nosso próprio servidor, sem Google Fonts ou serviços semelhantes.",
    h_keep="Por quanto tempo guardamos",
    keep="Enquanto você tiver uma conta. Quando você apaga a conta, todos os seus dados são removidos do banco de dados na hora. Eles podem permanecer nas cópias de segurança até que expirem, no máximo 90 dias, e depois somem também de lá. As cópias servem apenas para recuperação após uma falha.",
    h_browser="O que fica guardado no seu navegador",
    browser="No armazenamento do navegador (localStorage): sua chave de acesso, seu e-mail para preencher o formulário e o idioma e o tema escolhidos. O app precisa deles para funcionar; não há cookies de publicidade nem de análise, então também não há aviso de consentimento.",
    h_rights="Seus direitos",
    rights=[
        "<b>Obter seus dados</b>: menu “Mais” → “Baixar ou enviar dados” (Excel ou CSV).",
        "<b>Corrigi-los</b>: qualquer registro pode ser editado no app.",
        "<b>Apagar tudo</b>: menu “Mais” → “Excluir conta”. Não pode ser desfeito.",
        "<b>Pedir detalhes, se opor ou limitar o tratamento</b>: escreva para nós{SHORT}.",
        '<b>Reclamar</b> junto à autoridade de controle: Úřad pro ochranu osobních údajů, <a href="https://uoou.gov.cz" rel="noopener">uoou.gov.cz</a>.',
    ],
    h_security="Segurança",
    security="A conexão com o site é criptografada (HTTPS). As senhas são guardadas apenas como hash e o acesso é protegido contra tentativas de adivinhação: após várias tentativas erradas, ele é bloqueado por um tempo. Ao trocar a senha, todos os acessos antigos em outros dispositivos são encerrados.",
    h_age="Idade",
    age="O serviço não se destina a crianças menores de 15 anos.",
    h_changes="Alterações",
    changes="Se estas regras mudarem, atualizaremos esta página e a data no topo. Avisaremos sobre mudanças importantes no app.",
    op_prefix=", mantido por ",
    contact_prefix=" em ",
)


def page(lang: str, t: dict) -> str:
    langs = " ".join(
        f'<a href="/privacy?lang={code}" lang="{code}"'
        + (' aria-current="page"' if code == lang else "")
        + f">{name}</a>"
        for code, name in NAMES.items()
    )
    rows = "\n".join(f"    <tr><td>{escape(w)}</td><td>{escape(y)}</td></tr>" for w, y in t["rows"])

    def li(items):
        return "\n".join(f"    <li>{i}</li>" for i in items)

    who1 = escape(t["who1"]).replace("{OP}", '<span id="operator"></span>')
    who2 = escape(t["who2"]).replace("{LINK}", '<a id="contactLink" href="#"></a>')
    rights = [r.replace("{SHORT}", '<span id="contactShort"></span>') for r in t["rights"]]
    direction = ' dir="rtl"' if lang in RTL else ""
    return f"""<!DOCTYPE html>
<html lang="{lang}"{direction}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{escape(t["title"])}</title>
<link rel="icon" href="/static/icons/icon-192.png">
<link rel="stylesheet" href="/static/fonts/plex.css">
<link rel="stylesheet" href="/static/privacy.css">
</head>
<body>
<main data-operator-prefix="{escape(t["op_prefix"])}" data-contact-prefix="{escape(t["contact_prefix"])}">
  <div class="top"><a class="back" href="/">{escape(t["back"])}</a><nav class="langs">{langs}</nav></div>
  <h1>{escape(t["h1"])}</h1>
  <p class="updated">{escape(t["updated"])}</p>

  <div class="short">
    <p><b>{escape(t["short_head"])}</b></p>
    <ul>
{li(escape(s) for s in t["short"])}
    </ul>
  </div>

  <h2>{escape(t["h_who"])}</h2>
  <p>{who1}</p>
  <p id="contactLine">{who2}</p>

  <h2>{escape(t["h_data"])}</h2>
  <table>
    <tr><th>{escape(t["th_what"])}</th><th>{escape(t["th_why"])}</th></tr>
{rows}
  </table>
  <p class="muted">{escape(t["note"])}</p>

  <h2>{escape(t["h_basis"])}</h2>
  <p>{escape(t["basis"])}</p>

  <h2>{escape(t["h_access"])}</h2>
  <p>{escape(t["access"])}</p>
  <ul>
{li(t["vendors"])}
  </ul>
  <p>{escape(t["access2"])}</p>

  <h2>{escape(t["h_keep"])}</h2>
  <p>{escape(t["keep"])}</p>

  <h2>{escape(t["h_browser"])}</h2>
  <p>{escape(t["browser"])}</p>

  <h2>{escape(t["h_rights"])}</h2>
  <ul>
{li(rights)}
  </ul>

  <h2>{escape(t["h_security"])}</h2>
  <p>{escape(t["security"])}</p>

  <h2>{escape(t["h_age"])}</h2>
  <p>{escape(t["age"])}</p>

  <h2>{escape(t["h_changes"])}</h2>
  <p>{escape(t["changes"])}</p>
</main>
<script src="/static/privacy.js"></script>
</body>
</html>
"""


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for lang, t in T.items():
        (OUT / f"{lang}.html").write_text(page(lang, t), encoding="utf-8")
    print("built", ", ".join(sorted(T)))


if __name__ == "__main__":
    main()
