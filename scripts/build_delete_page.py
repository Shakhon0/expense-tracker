"""Builds app/static/delete-account/<lang>.html: how to delete the account, in every interface language.

Google Play asks for a page like this that works without the app installed.
Edit the texts here and run:  python -m scripts.build_delete_page
Button names ({MORE}, {DELETE}, {DATA}, {FORGOT}) are taken from the app's own translations,
so the page always says exactly what is written on the buttons. {LINK} → contact email (privacy.js).
"""

import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "static" / "delete-account"
I18N = ROOT / "app" / "static" / "i18n"
SITE = "moi-dengi.onrender.com"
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
BUTTONS = {
    "MORE": "Ещё",
    "DELETE": "Удалить аккаунт",
    "DATA": "Скачать или загрузить данные",
    "FORGOT": "Забыли пароль?",
}

T = {}

T["ru"] = dict(
    title="Удаление аккаунта — Мои деньги",
    back="← Мои деньги",
    h1="Как удалить аккаунт и все данные",
    lead="Удалить аккаунт можно в любой момент, бесплатно и без объяснения причин. Данные удаляются сразу и навсегда.",
    h_app="В приложении или на сайте",
    steps=[
        "Откройте приложение «Мои деньги» или сайт {SITE} и войдите в аккаунт.",
        "Откройте «{MORE}» — внизу экрана. На компьютере — круглая кнопка с первой буквой вашего email справа вверху.",
        "Нажмите «{DELETE}» и введите пароль для подтверждения.",
    ],
    tip="Если данные ещё нужны, сначала скачайте их: «{MORE}» → «{DATA}» (Excel или CSV).",
    h_cant="Не получается войти",
    cant1="Забыли пароль — нажмите «{FORGOT}» на экране входа, и на почту придёт ссылка для нового пароля.",
    cant2="Нет доступа к почте или аккаунту — напишите на {LINK} с адреса, на который зарегистрирован аккаунт. Удалим в течение 30 дней и ответим, когда будет готово.",
    h_gone="Что удаляется",
    gone="Всё: email, пароль (его хеш), все операции, суммы и комментарии, категории, счета, переводы, бюджеты, регулярные платежи, цели, ключи для автоматизаций Apple Pay и подписки на уведомления.",
    h_left="Что может остаться на время",
    left="Зашифрованные резервные копии базы хранятся не дольше 90 дней и затем удаляются автоматически. Хостинг хранит технические журналы запросов (IP, время) ограниченное время. Больше нигде копий нет.",
    privacy="Подробнее — в политике конфиденциальности.",
)

T["en"] = dict(
    title="Delete your account — My Money",
    back="← My Money",
    h1="How to delete your account and all your data",
    lead="You can delete your account at any time, free of charge and without giving a reason. The data is deleted immediately and permanently.",
    h_app="In the app or on the website",
    steps=[
        "Open the My Money app or {SITE} and sign in.",
        "Open “{MORE}” at the bottom of the screen. On a computer, click the round button with the first letter of your email at the top right.",
        "Tap “{DELETE}” and enter your password to confirm.",
    ],
    tip="If you still need your data, download it first: “{MORE}” → “{DATA}” (Excel or CSV).",
    h_cant="Can’t sign in?",
    cant1="Forgot your password? Tap “{FORGOT}” on the sign-in screen and you will get a link to set a new one.",
    cant2="No access to your email or account? Write to {LINK} from the address your account uses. We delete it within 30 days and reply when it is done.",
    h_gone="What is deleted",
    gone="Everything: your email, your password (its hash), all transactions, amounts and notes, categories, accounts, transfers, budgets, recurring payments, goals, keys for Apple Pay automations and notification subscriptions.",
    h_left="What may stay for a while",
    left="Encrypted database backups are kept for no more than 90 days and then deleted automatically. The hosting provider keeps technical request logs (IP address, time) for a limited period. There are no other copies.",
    privacy="More details in the privacy policy.",
)

T["cs"] = dict(
    title="Smazání uživatelského účtu — Moje peníze",
    back="← Moje peníze",
    h1="Jak smazat uživatelský účet a všechna data",
    lead="Uživatelský účet můžete smazat kdykoli, zdarma a bez udání důvodu. Data se smažou okamžitě a natrvalo.",
    h_app="V aplikaci nebo na webu",
    steps=[
        "Otevřete aplikaci Moje peníze nebo web {SITE} a přihlaste se.",
        "Dole na obrazovce otevřete „{MORE}“. Na počítači klikněte vpravo nahoře na kulaté tlačítko s prvním písmenem vašeho e-mailu.",
        "Klepněte na „{DELETE}“ a pro potvrzení zadejte heslo.",
    ],
    tip="Pokud data ještě potřebujete, nejdřív si je stáhněte: „{MORE}“ → „{DATA}“ (Excel nebo CSV).",
    h_cant="Nemůžete se přihlásit?",
    cant1="Zapomněli jste heslo? Na přihlašovací obrazovce klepněte na „{FORGOT}“ a e-mailem vám přijde odkaz pro nastavení nového.",
    cant2="Nemáte přístup k e-mailu nebo k účtu? Napište na {LINK} z adresy, na kterou je účet zaregistrovaný. Smažeme ho do 30 dnů a dáme vám vědět, až bude hotovo.",
    h_gone="Co se smaže",
    gone="Všechno: e-mail, heslo (jeho hash), všechny transakce, částky a poznámky, kategorie, účty, převody, rozpočty, pravidelné platby, cíle, klíče pro automatizace Apple Pay a odběry oznámení.",
    h_left="Co může dočasně zůstat",
    left="Zašifrované zálohy databáze se uchovávají nejvýš 90 dnů a pak se automaticky smažou. Hosting si po omezenou dobu ukládá technické záznamy požadavků (IP, čas). Žádné další kopie neexistují.",
    privacy="Podrobnosti najdete v zásadách ochrany soukromí.",
)

T["zh"] = dict(
    title="删除账户 — 我的钱",
    back="← 我的钱",
    h1="如何删除账户及全部数据",
    lead="您可以随时免费删除账户，无需说明原因。数据会立即永久删除。",
    h_app="在应用或网站中",
    steps=[
        "打开“我的钱”应用或网站 {SITE} 并登录。",
        "打开屏幕底部的“{MORE}”。在电脑上，点击右上角显示您邮箱首字母的圆形按钮。",
        "点击“{DELETE}”，并输入密码确认。",
    ],
    tip="如果还需要这些数据，请先下载：“{MORE}”→“{DATA}”（Excel 或 CSV）。",
    h_cant="无法登录？",
    cant1="忘记密码：在登录页面点击“{FORGOT}”，您会收到设置新密码的链接。",
    cant2="无法访问邮箱或账户：请用注册账户的邮箱发送邮件至 {LINK}。我们会在 30 天内删除，并在完成后回复您。",
    h_gone="会删除哪些内容",
    gone="全部内容：邮箱、密码（其哈希值）、所有交易、金额和备注、分类、账户、转账、预算、定期付款、目标、Apple Pay 自动化密钥以及通知订阅。",
    h_left="可能暂时保留的内容",
    left="加密的数据库备份最多保留 90 天，之后自动删除。托管服务商会在有限时间内保留技术访问日志（IP 地址、时间）。除此之外没有其他副本。",
    privacy="详情请见隐私政策。",
)

T["es"] = dict(
    title="Eliminar la cuenta — Mi dinero",
    back="← Mi dinero",
    h1="Cómo eliminar tu cuenta y todos tus datos",
    lead="Puedes eliminar tu cuenta en cualquier momento, gratis y sin dar explicaciones. Los datos se borran de inmediato y para siempre.",
    h_app="En la app o en el sitio web",
    steps=[
        "Abre la app Mi dinero o {SITE} e inicia sesión.",
        "Abre «{MORE}» en la parte inferior de la pantalla. En el ordenador, haz clic en el botón redondo con la primera letra de tu email, arriba a la derecha.",
        "Pulsa «{DELETE}» e introduce tu contraseña para confirmar.",
    ],
    tip="Si todavía necesitas tus datos, descárgalos antes: «{MORE}» → «{DATA}» (Excel o CSV).",
    h_cant="¿No puedes iniciar sesión?",
    cant1="¿Olvidaste la contraseña? Pulsa «{FORGOT}» en la pantalla de inicio de sesión y recibirás un enlace para crear una nueva.",
    cant2="¿No tienes acceso a tu correo o a la cuenta? Escribe a {LINK} desde la dirección con la que te registraste. La eliminamos en un plazo de 30 días y te avisamos cuando esté hecho.",
    h_gone="Qué se elimina",
    gone="Todo: tu email, tu contraseña (su hash), todas las operaciones, importes y comentarios, categorías, cuentas, transferencias, presupuestos, pagos recurrentes, metas, claves de automatizaciones de Apple Pay y suscripciones a notificaciones.",
    h_left="Qué puede quedar durante un tiempo",
    left="Las copias de seguridad cifradas de la base de datos se guardan como máximo 90 días y después se borran automáticamente. El proveedor de alojamiento guarda registros técnicos de solicitudes (IP, hora) durante un tiempo limitado. No hay más copias.",
    privacy="Más detalles en la política de privacidad.",
)

T["hi"] = dict(
    title="खाता हटाएँ — मेरा पैसा",
    back="← मेरा पैसा",
    h1="अपना खाता और सारा डेटा कैसे हटाएँ",
    lead="आप कभी भी, मुफ़्त में और बिना कारण बताए अपना खाता हटा सकते हैं। डेटा तुरंत और हमेशा के लिए हट जाता है।",
    h_app="ऐप या वेबसाइट में",
    steps=[
        "“मेरा पैसा” ऐप या {SITE} खोलें और साइन इन करें।",
        "स्क्रीन के नीचे “{MORE}” खोलें। कंप्यूटर पर, ऊपर दाईं ओर अपने ईमेल के पहले अक्षर वाला गोल बटन दबाएँ।",
        "“{DELETE}” दबाएँ और पुष्टि के लिए अपना पासवर्ड डालें।",
    ],
    tip="अगर डेटा अभी चाहिए, तो पहले डाउनलोड कर लें: “{MORE}” → “{DATA}” (Excel या CSV)।",
    h_cant="साइन इन नहीं हो रहा?",
    cant1="पासवर्ड भूल गए? साइन-इन स्क्रीन पर “{FORGOT}” दबाएँ, नया पासवर्ड बनाने का लिंक ईमेल पर आएगा।",
    cant2="ईमेल या खाते तक पहुँच नहीं है? जिस पते से खाता बना है, उससे {LINK} पर लिखें। हम 30 दिनों के भीतर खाता हटा देंगे और पूरा होने पर जवाब देंगे।",
    h_gone="क्या हटाया जाता है",
    gone="सब कुछ: ईमेल, पासवर्ड (उसका हैश), सभी लेन-देन, राशियाँ और टिप्पणियाँ, श्रेणियाँ, खाते, ट्रांसफ़र, बजट, नियमित भुगतान, लक्ष्य, Apple Pay ऑटोमेशन की कुंजियाँ और सूचना सदस्यताएँ।",
    h_left="कुछ समय तक क्या रह सकता है",
    left="डेटाबेस के एन्क्रिप्टेड बैकअप अधिकतम 90 दिनों तक रखे जाते हैं, फिर अपने आप हट जाते हैं। होस्टिंग प्रदाता तकनीकी अनुरोध लॉग (IP पता, समय) सीमित समय तक रखता है। इसके अलावा कोई प्रति नहीं है।",
    privacy="अधिक जानकारी गोपनीयता नीति में।",
)

T["fr"] = dict(
    title="Supprimer le compte — Mon argent",
    back="← Mon argent",
    h1="Comment supprimer votre compte et toutes vos données",
    lead="Vous pouvez supprimer votre compte à tout moment, gratuitement et sans donner de raison. Les données sont supprimées immédiatement et définitivement.",
    h_app="Dans l’application ou sur le site",
    steps=[
        "Ouvrez l’application Mon argent ou {SITE} et connectez-vous.",
        "Ouvrez « {MORE} » en bas de l’écran. Sur ordinateur, cliquez sur le bouton rond avec la première lettre de votre e-mail, en haut à droite.",
        "Appuyez sur « {DELETE} » et saisissez votre mot de passe pour confirmer.",
    ],
    tip="Si vous avez encore besoin de vos données, téléchargez-les d’abord : « {MORE} » → « {DATA} » (Excel ou CSV).",
    h_cant="Impossible de vous connecter ?",
    cant1="Mot de passe oublié ? Appuyez sur « {FORGOT} » sur l’écran de connexion : vous recevrez un lien pour en créer un nouveau.",
    cant2="Plus d’accès à votre e-mail ou à votre compte ? Écrivez à {LINK} depuis l’adresse utilisée pour le compte. Nous le supprimons sous 30 jours et vous répondons une fois que c’est fait.",
    h_gone="Ce qui est supprimé",
    gone="Tout : votre e-mail, votre mot de passe (son hachage), toutes les opérations, montants et commentaires, catégories, comptes, virements, budgets, paiements récurrents, objectifs, clés des automatisations Apple Pay et abonnements aux notifications.",
    h_left="Ce qui peut rester un temps",
    left="Les sauvegardes chiffrées de la base de données sont conservées 90 jours au maximum, puis supprimées automatiquement. L’hébergeur conserve des journaux techniques des requêtes (adresse IP, heure) pendant une durée limitée. Il n’existe aucune autre copie.",
    privacy="Plus de détails dans la politique de confidentialité.",
)

T["ar"] = dict(
    title="حذف الحساب — أموالي",
    back="→ أموالي",
    h1="كيف تحذف حسابك وجميع بياناتك",
    lead="يمكنك حذف حسابك في أي وقت، مجانًا ودون ذكر السبب. تُحذف البيانات فورًا وبشكل نهائي.",
    h_app="في التطبيق أو على الموقع",
    steps=[
        "افتح تطبيق «أموالي» أو الموقع {SITE} وسجّل الدخول.",
        "افتح «{MORE}» أسفل الشاشة. على الكمبيوتر، اضغط الزر الدائري الذي يحمل الحرف الأول من بريدك الإلكتروني في أعلى الصفحة.",
        "اضغط «{DELETE}» وأدخل كلمة المرور للتأكيد.",
    ],
    tip="إذا كنت لا تزال تحتاج بياناتك، نزّلها أولًا: «{MORE}» ← «{DATA}» (Excel أو CSV).",
    h_cant="لا تستطيع تسجيل الدخول؟",
    cant1="نسيت كلمة المرور؟ اضغط «{FORGOT}» في شاشة تسجيل الدخول وستصلك رسالة برابط لتعيين كلمة مرور جديدة.",
    cant2="لا يمكنك الوصول إلى بريدك أو حسابك؟ اكتب إلى {LINK} من العنوان المسجّل به الحساب. نحذفه خلال 30 يومًا ونردّ عليك عند الانتهاء.",
    h_gone="ما الذي يُحذف",
    gone="كل شيء: بريدك الإلكتروني، كلمة المرور (قيمتها المجزّأة)، جميع العمليات والمبالغ والملاحظات، الفئات، الحسابات، التحويلات، الميزانيات، المدفوعات المتكررة، الأهداف، مفاتيح أتمتة Apple Pay واشتراكات الإشعارات.",
    h_left="ما قد يبقى لفترة",
    left="تُحفظ النسخ الاحتياطية المشفّرة لقاعدة البيانات مدة لا تزيد على 90 يومًا ثم تُحذف تلقائيًا. يحتفظ مزوّد الاستضافة بسجلات تقنية للطلبات (عنوان IP والوقت) لفترة محدودة. لا توجد نسخ أخرى.",
    privacy="مزيد من التفاصيل في سياسة الخصوصية.",
)

T["pt"] = dict(
    title="Excluir a conta — Meu dinheiro",
    back="← Meu dinheiro",
    h1="Como excluir sua conta e todos os seus dados",
    lead="Você pode excluir sua conta a qualquer momento, de graça e sem dar motivo. Os dados são apagados na hora e para sempre.",
    h_app="No app ou no site",
    steps=[
        "Abra o app Meu dinheiro ou {SITE} e entre na sua conta.",
        "Abra “{MORE}” na parte de baixo da tela. No computador, clique no botão redondo com a primeira letra do seu e-mail, no canto superior direito.",
        "Toque em “{DELETE}” e digite sua senha para confirmar.",
    ],
    tip="Se ainda precisar dos dados, baixe-os antes: “{MORE}” → “{DATA}” (Excel ou CSV).",
    h_cant="Não consegue entrar?",
    cant1="Esqueceu a senha? Toque em “{FORGOT}” na tela de entrada e você receberá um link para criar uma nova.",
    cant2="Sem acesso ao e-mail ou à conta? Escreva para {LINK} a partir do endereço usado na conta. Excluímos em até 30 dias e avisamos quando estiver feito.",
    h_gone="O que é excluído",
    gone="Tudo: seu e-mail, sua senha (o hash dela), todas as operações, valores e comentários, categorias, contas, transferências, orçamentos, pagamentos recorrentes, metas, chaves das automações do Apple Pay e inscrições em notificações.",
    h_left="O que pode ficar por um tempo",
    left="As cópias de segurança criptografadas do banco de dados ficam guardadas por no máximo 90 dias e depois são apagadas automaticamente. A hospedagem guarda registros técnicos de acesso (IP, horário) por tempo limitado. Não existem outras cópias.",
    privacy="Mais detalhes na política de privacidade.",
)


def buttons(lang: str) -> dict[str, str]:
    """The button names exactly as the app shows them in this language."""
    if lang == "ru":
        return dict(BUTTONS)
    text = (I18N / f"{lang}.js").read_text(encoding="utf-8")
    found = {}
    for key, russian in BUTTONS.items():
        m = re.search(r"^" + re.escape(f'"{russian}"') + r':\s*"((?:[^"\\]|\\.)*)"', text, re.M)
        if not m:
            raise SystemExit(f"{lang}: no translation for {russian!r} in i18n/{lang}.js")
        found[key] = m.group(1)
    return found


def fill(text: str, names: dict[str, str]) -> str:
    """Escape the text, then put in the bold button names, the site and the contact link."""
    out = escape(text)
    for key, name in names.items():
        out = out.replace("{" + key + "}", f"<b>{escape(name)}</b>")
    out = out.replace("{SITE}", f'<a href="/">{SITE}</a>')
    return out.replace("{LINK}", '<a id="contactLink" href="#"></a>')


def page(lang: str, t: dict) -> str:
    names = buttons(lang)
    langs = " ".join(
        f'<a href="/delete-account?lang={code}"' + (' aria-current="page"' if code == lang else "") + f">{name}</a>"
        for code, name in NAMES.items()
    )
    steps = "\n".join(f"    <li>{fill(s, names)}</li>" for s in t["steps"])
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
<main>
  <div class="top"><a class="back" href="/">{escape(t["back"])}</a><nav class="langs">{langs}</nav></div>
  <h1>{escape(t["h1"])}</h1>
  <p>{escape(t["lead"])}</p>

  <h2>{escape(t["h_app"])}</h2>
  <ol>
{steps}
  </ol>
  <p class="muted">{fill(t["tip"], names)}</p>

  <h2>{escape(t["h_cant"])}</h2>
  <p id="forgotLine" hidden>{fill(t["cant1"], names)}</p>
  <p id="contactLine">{fill(t["cant2"], names)}</p>

  <h2>{escape(t["h_gone"])}</h2>
  <p>{escape(t["gone"])}</p>

  <h2>{escape(t["h_left"])}</h2>
  <p>{escape(t["left"])}</p>
  <p><a href="/privacy?lang={lang}">{escape(t["privacy"])}</a></p>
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
