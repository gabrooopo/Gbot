"""Every message the economy sends, in English and Arabic, plus language detection.

Use:  tr(lang, "key", name=...)   where lang is "en" or "ar".
"""
MESSAGES = {
    "balance": {
        "en": "💳 **{name}** has {amount}",
        "ar": "💳 رصيد **{name}**: {amount}",
    },
    "daily_wait": {
        "en": "⏳ come back in **{time}** for your daily",
        "ar": "⏳ ارجع بعد **{time}** حتى تاخذ راتبك اليومي",
    },
    "daily_ok": {
        "en": "🎁 you got {amount}!\nBalance: {balance}",
        "ar": "🎁 استلمت {amount}!\nرصيدك: {balance}",
    },
    "daily_bonus": {
        "en": "🔥 Streak bonus! Your salary was multiplied by **x{mult}** (claim #{n}, it was {base})",
        "ar": "🔥 مكافأة التتابع! راتبك تضاعف **x{mult}** (المرة {n}، كان {base})",
    },
    "daily_next": {
        "en": "Next multiplier in {k} claim(s)",
        "ar": "المضاعفة الجاية بعد {k} استلام",
    },
    "work_wait": {
        "en": "⏳ you are tired, work again in **{time}**",
        "ar": "⏳ انت تعبان، اشتغل مرة ثانية بعد **{time}**",
    },
    "work_ok": {
        "en": "💼 you {job} and earned {amount}\nBalance: {balance}",
        "ar": "💼 {job} وكسبت {amount}\nرصيدك: {balance}",
    },
    "err_bot": {
        "en": "bots don't need money",
        "ar": "البوتات ما تحتاج فلوس",
    },
    "err_self": {
        "en": "you can't pay yourself",
        "ar": "ما تقدر تحوّل لنفسك",
    },
    "err_zero": {
        "en": "amount must be more than 0",
        "ar": "المبلغ لازم يكون أكبر من 0",
    },
    "err_nan": {
        "en": "amount must be a number or `all`",
        "ar": "المبلغ لازم يكون رقم أو `all`",
    },
    "err_not_enough": {
        "en": "you only have {amount}",
        "ar": "عندك بس {amount}",
    },
    "pay_ok": {
        "en": "💸 {sender} paid {receiver} {amount}\nYour balance: {balance}",
        "ar": "💸 {sender} حوّل {amount} لـ {receiver}\nرصيدك: {balance}",
    },
    "cf_bad_side": {
        "en": "pick `heads` or `tails` (صورة / كتابة)",
        "ar": "اختار `heads` أو `tails` (صورة / كتابة)",
    },
    "cf_limit": {
        "en": "⏳ you used all {max} flips, the next one is in **{time}**",
        "ar": "⏳ استخدمت كل محاولاتك ({max})، المحاولة الجاية بعد **{time}**",
    },
    "cf_win": {
        "en": "🪙 it's **{result}**! you won {amount}",
        "ar": "🪙 طلعت **{result}**! ربحت {amount}",
    },
    "cf_lose": {
        "en": "🪙 it's **{result}**... you lost {amount}",
        "ar": "🪙 طلعت **{result}**... خسرت {amount}",
    },
    "cf_tail": {
        "en": "Balance: {balance}\nFlips left: {left}/{max} (every 12 hours)",
        "ar": "رصيدك: {balance}\nمحاولات باقية: {left}/{max} (كل 12 ساعة)",
    },
    "cf_bonus_line": {
        "en": "🎁 Bonus flips left: {bonus}",
        "ar": "🎁 محاولات إضافية باقية: {bonus}",
    },
    "flips_ok": {
        "en": "✅ gave {amount} extra coinflips to {name}\nThey now have {bonus} bonus flips",
        "ar": "✅ أعطيت {name} {amount} محاولة إضافية بالمراهنة\nعنده الحين {bonus} محاولة إضافية",
    },
    "add_ok": {
        "en": "✅ gave {amount} to {name}\nTheir balance: {balance}",
        "ar": "✅ أعطيت {name} مبلغ {amount}\nرصيده: {balance}",
    },
    "remove_ok": {
        "en": "✅ took {amount} from {name}\nTheir balance: {balance}",
        "ar": "✅ سحبت {amount} من {name}\nرصيده: {balance}",
    },
    "luck_show": {
        "en": "🍀 coinflip win chance is **{percent}%**",
        "ar": "🍀 نسبة الربح بالمراهنة هسه **{percent}%**",
    },
    "luck_set": {
        "en": "✅ coinflip win chance is now **{percent}%**",
        "ar": "✅ صارت نسبة الربح بالمراهنة **{percent}%**",
    },
    "luck_bad": {
        "en": "percent must be a number from 0 to 100",
        "ar": "النسبة لازم تكون رقم من 0 إلى 100",
    },
    # ---- lottery
    "lot_title": {"en": "🎟️ Lottery", "ar": "🎟️ القرعة"},
    "lot_desc": {
        "en": "Entry fee: **{fee}**\nPlayers: **{count}**\nPot: **{pot}**\n\n"
              "Press **Join** to enter. One random player wins the whole pot!",
        "ar": "سعر الدخول: **{fee}**\nالمشاركين: **{count}**\nالجائزة: **{pot}**\n\n"
              "اضغط **انضم** حتى تشارك. واحد عشوائي ياخذ الفلوس كلها!",
    },
    "lot_players": {"en": "Players", "ar": "المشاركين"},
    "lot_more": {"en": "+{n} more", "ar": "+{n} غيرهم"},
    "lot_btn_join": {"en": "Join", "ar": "انضم"},
    "lot_btn_start": {"en": "Start", "ar": "ابدأ"},
    "lot_btn_cancel": {"en": "Cancel", "ar": "إلغاء"},
    "lot_joined": {
        "en": "✅ you joined the lottery and paid {fee}\nBalance: {balance}",
        "ar": "✅ شاركت بالقرعة ودفعت {fee}\nرصيدك: {balance}",
    },
    "lot_already": {
        "en": "you already joined this lottery",
        "ar": "انت مشارك بالقرعة من قبل",
    },
    "lot_no_money": {
        "en": "you need {fee} to join, you only have {balance}",
        "ar": "تحتاج {fee} حتى تشارك، وعندك بس {balance}",
    },
    "lot_owner_only": {
        "en": "only the owner can press this button",
        "ar": "الاونر بس يقدر يضغط هذا الزر",
    },
    "lot_need_players": {
        "en": "at least 2 players are needed to start",
        "ar": "لازم يكون فيه لاعبين اثنين على الأقل حتى تبدأ",
    },
    "lot_over": {
        "en": "this lottery is already over",
        "ar": "هالقرعة خلصت",
    },
    "lot_winner": {
        "en": "🎉 {winner} won the lottery and took **{pot}**!\n({count} players)",
        "ar": "🎉 {winner} فاز بالقرعة وأخذ **{pot}**!\n({count} مشاركين)",
    },
    "lot_bonus": {
        "en": "🍀 LUCKY! The prize was multiplied by **x{mult}** (it was {base})",
        "ar": "🍀 حظ عالي! الجائزة تضاعفت **x{mult}** (كانت {base})",
    },
    "lot_final_title": {"en": "🎟️ Lottery finished", "ar": "🎟️ القرعة خلصت"},
    "lot_final_desc": {
        "en": "Winner: {winner}\nPot: **{pot}**\nPlayers: **{count}**",
        "ar": "الفائز: {winner}\nالجائزة: **{pot}**\nالمشاركين: **{count}**",
    },
    "lot_cancel_title": {"en": "🎟️ Lottery cancelled", "ar": "🎟️ القرعة انلغت"},
    "lot_cancelled": {
        "en": "❌ lottery cancelled, everyone got {fee} back ({count} players)",
        "ar": "❌ انلغت القرعة ورجعت لكل واحد {fee} ({count} مشاركين)",
    },
    "lb_title": {"en": "💰 Leaderboard", "ar": "💰 المتصدرين"},
    "lb_empty": {"en": "nobody has money yet", "ar": "ما أحد عنده فلوس للحين"},
    # ---- store
    "st_title": {"en": "🛒 Store", "ar": "🛒 المتجر"},
    "st_balance": {"en": "Your balance: **{balance}**", "ar": "رصيدك: **{balance}**"},
    "st_work_name": {"en": "💼 Work level", "ar": "💼 لفل العمل"},
    "st_luck_name": {"en": "🍀 Luck level", "ar": "🍀 لفل الحظ"},
    "st_work_now": {
        "en": "Level **{level}/{max}**\nPay: {low} - {high}\nCooldown: {cooldown}",
        "ar": "اللفل **{level}/{max}**\nالراتب: {low} - {high}\nالكولداون: {cooldown}",
    },
    "st_luck_now": {
        "en": "Level **{level}/{max}**\nCoinflip win chance: **{chance}%**\nLottery chance: x{weight}",
        "ar": "اللفل **{level}/{max}**\nحظ المراهنة: **{chance}%**\nحظ القرعة: x{weight}",
    },
    "st_work_next": {
        "en": "\n\n⬆️ Level {level}: {low} - {high}, cooldown {cooldown}\nPrice: **{price}**",
        "ar": "\n\n⬆️ لفل {level}: {low} - {high}، كولداون {cooldown}\nالسعر: **{price}**",
    },
    "st_luck_next": {
        "en": "\n\n⬆️ Level {level}: win chance {chance}%, lottery x{weight}\nPrice: **{price}**",
        "ar": "\n\n⬆️ لفل {level}: حظ المراهنة {chance}%، القرعة x{weight}\nالسعر: **{price}**",
    },
    "st_max": {"en": "\n\n✅ Max level", "ar": "\n\n✅ وصلت اللفل الاخير"},
    "st_btn_work": {"en": "Upgrade work", "ar": "ارفع لفل العمل"},
    "st_btn_luck": {"en": "Upgrade luck", "ar": "ارفع لفل الحظ"},
    "st_btn_max": {"en": "Max", "ar": "الاخير"},
    "st_not_yours": {"en": "❌ this is not your store, use !store", "ar": "❌ هذا مو متجرك، اكتب !متجر"},
    "st_need_more": {
        "en": "❌ you need **{price}** and you have **{balance}**",
        "ar": "❌ تحتاج **{price}** وعندك **{balance}**",
    },
    "st_is_max": {"en": "❌ you are already at the max level", "ar": "❌ انت بالفعل باخر لفل"},
    "st_bought_work": {
        "en": "✅ work is now level **{level}**!\nBalance: {balance}",
        "ar": "✅ لفل العمل صار **{level}**!\nرصيدك: {balance}",
    },
    "st_bought_luck": {
        "en": "✅ luck is now level **{level}**!\nBalance: {balance}",
        "ar": "✅ لفل الحظ صار **{level}**!\nرصيدك: {balance}",
    },
}


def tr(lang: str, key: str, **kw) -> str:
    return MESSAGES[key][lang].format(**kw)


def has_arabic(text) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in str(text))


def lang_ctx(ctx) -> str:
    """Prefix commands: Arabic anywhere in the message -> Arabic reply."""
    return "ar" if has_arabic(ctx.message.content) else "en"


def lang_slash(interaction) -> str:
    """Slash names are English, so only Arabic typed inside an option counts."""
    try:
        values = list(vars(interaction.namespace).values())
    except TypeError:
        values = []
    return "ar" if any(has_arabic(v) for v in values if isinstance(v, str)) else "en"
