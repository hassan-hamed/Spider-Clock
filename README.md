# Spider Clock — الساعة العنكبوتية الميكانيكية (v2.0)

### العربية

تطبيق سطح مكتب تفاعلي لساعة ميكانيكية على طراز **Steampunk** بروح فنية عالية، مبني بلغة **Python** باستخدام `Pygame` و `PyCairo` و `NumPy`. يدمج المشروع بين الرسوم المتجهة الدقيقة (`SVG Bezier Paths`) والحركات الفيزيائية السلسة مع أداء محسن ومؤثرات صوتية مولدة برمجياً.

#### أبرز التطويرات في الإصدار 2.0
- **هيكلة معيارية احترافية (Modular Architecture):** تقسيم الكود إلى حزمة منظمة (`config`, `svg_paths`, `animation`, `audio`, `renderer`, `app`) مع اختبارات `unittest`.
- **إصلاح خطأ تأخر العقارب (Bug Fix):** استجابة فورية وسلسة لعقربي الساعات والدقائق عند التقديم/التأخير بالأسهم أو عجلة الماوس (بدلاً من التأخر حتى 5.5 ثوانٍ في الإصدار السابق).
- **تحسين كبير في الأداء (Smart Layer Caching):** تخزين مؤقت للخلفية المتوهجة والأرقام المضيئة والتروس الخلفية المموهة لتقليل استهلاك المعالج والحفاظ على سلاسة `60 FPS`.
- **5 ثيمات لونية احترافية (`T`):** Amber Mechanical، Cyber Blue، Emerald Matrix، Crimson Arachnid، و Violet Steampunk.
- **صوت ميكانيكي مولد برمجياً (`M`):** صوت تكة ساعة (Tick/Tock) وجرس عند رأس الساعة وصوت تنبيه باستخدام `NumPy` دون أي ملفات صوتية خارجية.
- **تفاعل حي بالماوس والعنكبوت:** تحريك الماوس يعطي عمقاً ثلاثي الأبعاد (Parallax) للتروس، والنقر على العنكبوت يجعله يرتد على خيطه مع تحريك أرجله بالكامل (تفعيل حركات `handMin` و `handHr` غير المستخدمة سابقاً).
- **واجهة HUD زجاجية + منبّه ومؤقّت + لقطات شاشة:** ساعة رقمية (12/24 ساعة) وتاريخ، منبّه تفاعلي (`A`)، مؤقّت تنازلي (`X`)، قائمة اختصارات (`H`)، وحفظ صور `PNG` بضغطة زر (`S`).

---

### English

An interactive, steampunk-inspired mechanical desktop clock built with **Python**, **Pygame**, **PyCairo**, and **NumPy**. It combines crisp cubic-Bezier SVG vector rendering, damped physical motion, procedural sound synthesis, and an optimized multi-layer Cairo pipeline.

#### Key Upgrades in v2.0
- **Clean Modular Package Architecture:** Refactored from a single script into dedicated modules (`config`, `svg_paths`, `animation`, `audio`, `renderer`, `app`) with automated unit tests (`tests/test_spider_clock.py`).
- **Instant Hand Stepping Bug Fix:** Fixed the original 5.5-second lag when stepping time with arrow keys or resetting to live time—hands now smoothly tween immediately (`0.35s` cubic ease-out).
- **Smart Rendering Cache:** Caches static ambient radial glow, watchmaker calibration ticks, blurred numerals, and stationary deep-background blurred gears to slash CPU load and keep a silky 60 FPS even in fullscreen.
- **5 Curated Color Themes (`T` / `Shift+T`):** *Amber Mechanical*, *Cyber Blue*, *Emerald Matrix*, *Crimson Arachnid*, and *Violet Steampunk*.
- **Procedural Mechanical Audio (`M`):** Synthesizes realistic alternating tick-tock escapement clicks, hourly chimes, and alarm pulses purely in NumPy (zero external audio assets).
- **Mouse Parallax & Interactive Spider Physics:** Moving the pointer gently shifts gears with depth parallax; clicking the spider triggers a damped silk-thread bounce and activates all leg morph targets (`handSec`, `handMin`, `handHr`, and `face`).
- **Glassmorphic HUD, Alarm, Timer & Screenshots:** Digital clock/date bar (`D`), 12h/24h toggle (`C`), in-app alarm setter (`A`), countdown timer (`X`), interactive help overlay (`H`), and PNG snapshot export (`S`).

---

## Installation & Usage | التثبيت والتشغيل

```bash
git clone https://github.com/hassan-hamed/Spider-Clock.git
cd Spider-Clock
pip install -r requirements.txt
python main.py
```

### CLI Options | خيارات سطر الأوامر

```bash
python main.py --theme cyber --time 09:07:07
python main.py --alarm 14:30 --timer 05:00
python main.py --fullscreen --12h --mute
```

### Controls | اختصارات التحكم

| Key / Action | Function | الوظيفة |
| :--- | :--- | :--- |
| `P` / `Space` | Pause / Resume (or dismiss alert) | إيقاف مؤقت / استئناف (أو إيقاف التنبيه) |
| `Left` / `Right` | Step ±1 min (`Shift`: 1h, `Ctrl`: 10s) | تقديم/تأخير دقيقة (`Shift`: ساعة، `Ctrl`: 10 ثوانٍ) |
| `Mouse Wheel` | Wind time ±1 min (`Shift`: 1h) | تدوير الوقت بعجلة الماوس |
| `Left Click` on Spider | Silk-thread bounce + leg flex | ارتداد العنكبوت وتحريك الأرجل |
| `R` | Return to live system time | العودة للوقت الحقيقي |
| `T` / `Shift+T` | Cycle 5 color themes | التبديل بين 5 ثيمات لونية |
| `M` | Mute / Unmute mechanical audio | كتم / تشغيل الصوت الميكانيكي |
| `D` / `U` | Toggle Digital Bar / Full HUD | إظهار/إخفاء الساعة الرقمية / الواجهة |
| `C` | Toggle 12h / 24h format | التبديل بين نظام 12 و 24 ساعة |
| `A` | Set or clear Alarm (`HH:MM`) | ضبط أو مسح المنبّه |
| `X` / `Shift+X` | Cycle Timer (1/5/15m) / Cancel | تشغيل مؤقّت تنازلي / إلغاؤه |
| `S` | Save PNG screenshot | حفظ لقطة شاشة PNG |
| `F` / `F11` | Toggle Fullscreen | ملء الشاشة |
| `H` / `?` | Toggle Help Overlay | إظهار/إخفاء قائمة الاختصارات |
| `ESC` / `Q` | Quit | إغلاق البرنامج |

### Running Tests | تشغيل الاختبارات

```bash
python -m unittest discover -s tests -v
```
