# core/

الأشياء المشتركة اللي تستخدمها باقي الملفات. غالباً ما تحتاج تعدّل هنا، بس تستورد منها.

| الملف | شنو يسوي |
|---|---|
| `bot.py` | ينشئ البوت (`bot`) ويحمّل كل ملفات `commands/` و `events/` تلقائي (ملفات `.py` ومجلدات فيها `__init__.py`، وما يحمّل اللي اسمه يبدأ بـ `_`). اذا ملف فيه غلط يطبع `FAILED` ويكمّل |
| `database.py` | **ملف `data.db`** (SQLite عن طريق `aiosqlite`): التوكن والاونرز والادمنز والفلوس واللفلات والقرعات. يحمّل كل شي بالذاكرة اول ما ينستورد، و`save()` يكتب التغييرات بس بمعاملة وحدة. ينقل من `bot.json` او `apikeys/data/economy.json` القديمة اذا `data.db` مو موجود |
| `voice.py` | الروم الصوتي: `connect()` يدخل او ينتقل، `play()` يشغّل صوت (الان او بالطابور)، `stop` `skip` `pause` `set_volume` `describe`. يستعملها `!join` `!leave` واللوحة |
| `sounds.py` | ملفات الساوند بورد بمجلد `sounds/` (رفع، تسمية، حذف، فحص انه mp3). مكتبة بايثون القياسية فقط |
| `setup.py` | `ensure_setup()`: اول تشغيل اذا الاونرز فاضيين او التوكن ناقص يسأل بـ `input()` ويحفظ (وبالموقع يطلع صندوق جواب تحت الكونسول) |
| `config.py` | `BASE_DIR` (مكان المشروع) و `MAIN_CHANNEL` (روم الترحيب والريستارت) و `load_token()` (يقرا التوكن من `data.db`) |
| `storage.py` | `data` و `admins` و `save_data()`: الاونرز والادمنز (من `data.db`) |
| `permissions.py` | `is_owner` و `is_admin` وديكوريترز الصلاحيات `prefix_owner` `prefix_admin` `slash_owner` `slash_admin` |
| `restart.py` | `restart_bot()`: يعيد تشغيل البوت ويرجع يرسل DONE بنفس الروم |
| `log.py` | `log(kind, text)` و `who(user)` و `where(channel)`: يطبع كل شي بالتيرمنال ويحفظه بـ `log.log` |
| `wordfilter.py` | `find_banned(text)`: يرجع `"en"` او `"ar"` اذا فيه كلمة ممنوعة من `en.txt` / `ar.txt` |

## امثلة

```python
from core.permissions import prefix_admin, is_owner
from core.storage import data, save_data
from core.log import log, who, where

log("MOD", f"{who(ctx.author)} سوى شي بـ {where(ctx.channel)}")
```

## قواعد مهمة

- `data` و `admins` اكبر من انك تسوي `data = load(...)`: عدّل على نفس الكائن بعدين `save_data()`.
- اي نص من المستخدم تسجله بـ `log` مرره على `hide_banned(...)` حتى الكلمة الممنوعة ما تنطبع.
- `log.log` ينحفظ بنفس مكان `main.py` (اعدادات الحجم بأول `log.py`).