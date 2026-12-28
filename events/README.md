# events/

كل event بملف لحاله، والبوت يحمّلهم لحالهم. الملف يعرّف `setup(bot)` ويسجل الـ listener.

## الـ events الحالية

| الملف | شنو يسوي |
|---|---|
| `on_ready.py` | يطبع ان البوت جاهز وعدد السيرفرات، ويرسل DONE بعد الريستارت |
| `on_message.py` | يطبع كل رسالة بالتيرمنال (سيرفر/#قناة، مين، النص)، ويحذف الرسائل اللي فيها كلمة ممنوعة ويخصم 100 فلوس. يعالج التعديل والحذف ايضاً |
| `on_command_log.py` | يطبع كل كوماند (`!` و `/`) يُستخدم |
| `on_command_error.py` | يعالج اخطاء كوماندات `!` (صلاحيات، ارجومنت ناقص...) |
| `on_app_command_error.py` | يعالج اخطاء كوماندات `/` |
| `on_member_join.py` | يرحب بالعضو الجديد ويسجل دخوله |
| `on_member_remove.py` | يسجل خروج العضو |

## اضافة event جديد

1. انسخ `_template.py` وسمّيه على اسم الـ event مثل `on_reaction_add.py`.
2. غيّر الاسم داخل `bot.add_listener(...)` (لازم يطابق اسم event ديسكورد).
3. ريستارت.

```python
async def setup(bot):
    async def on_reaction_add(reaction, user):
        ...

    bot.add_listener(on_reaction_add, "on_reaction_add")
```

## ملاحظات

- اكثر من ملف يقدر يسمع لنفس الـ event (مثلا `on_message` موجود بالفلتر وتقدر تضيف غيره).
- الكلمة الممنوعة ما تنطبع ابداً. اذا تسجل نص مستخدم استخدم `hide_banned(...)` من `core.log`.
- محتاج صلاحية **Manage Messages** للبوت حتى `on_message.py` يحذف.