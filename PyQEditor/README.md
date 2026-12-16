# PyQEditor

**PyQEditor** یک بازنویسی آزاد و پایتونی از ابزار **QEditor** مخصوص ساخت مأموریت و ادیت فایل‌های بازی **IGI 2: Covert Strike** است. این برنامه فقط با پایتون استاندارد (Tkinter) نوشته شده و به هیچ کتابخانه جانبی نیاز ندارد.

---

## نصب و اجرا (ویندوز)

1. پایتون ۳.۸ یا جدیدتر را از [python.org](https://www.python.org/downloads/) نصب کنید (گزینه `tcl/tk and IDLE` فعال باشد — به‌صورت پیش‌فرض فعال است).
2. روی `run.bat` دوبار کلیک کنید، یا در خط فرمان:

```
python pyqeditor.py
```

3. از منوی **File → Open QEditor Folder** پوشه اصلی QEditor (همان پوشه‌ای که `QFiles`، `AIFiles` و `keywords.txt` داخل آن است) را انتخاب کنید. همه تب‌ها به‌صورت خودکار به پوشه‌های مرتبط وصل می‌شوند. مسیر انتخابی در `pyqeditor_settings.json` ذخیره می‌شود و دفعه بعد خودکار بازیابی می‌شود.

## امکانات

| تب | کارکرد |
|---|---|
| **Script Editor** | مرور و ویرایش اسکریپت‌های `.qsc` با درخت فایل، باز کردن چند فایل همزمان، رنگی‌سازی کلمات کلیدی بر اساس `keywords.txt`، شماره خط، جستجو و ذخیره گروهی |
| **AI Editor** | ویرایش فایل‌های JSON دشمن‌ها در `AIFiles` (تعداد، نوع AI، مدل، اسلحه، friendly و guardGenerator) با منوی کشویی مدل‌ها و ذخیره با فرمت تب‌دار مثل فایل‌های اصلی |
| **Models Browser** | جستجو در ۶۲۲ مدل بازی (`IGIModels.json`) و کپی کردن Model ID با دوبار کلیک |
| **Weapons** | ویرایش گروه‌های اسلحه (`QWeapons/Group/*.json`) با جدول قابل ویرایش + نمایش رشته‌های داخل `weaponconfig.qvm` |
| **Compiler / Tools** | ابزارهای پایتونی (پایین را ببینید) |

## ابزارهای پایتونی (تب Compiler / Tools)

- **Syntax Check**: تجزیه کامل زبان QSC با گزارش خطا شامل شماره خط و ستون (پرانتز باز، ویرگول جاافتاده، رشته بسته‌نشده، تابع ناشناس و ...). امکان بررسی یک فایل یا کل پوشه.
- **QVM Inspector**: باز کردن فایل‌های باینری `.qvm` (فرمت `LOOP`) و نمایش هدر، جدول رشته‌ها و دیسمبل نمادین بایت‌کد — فرمت از روی فایل‌های واقعی مهندسی معکوس شده است.
- **Compile (QSC → QVM)**: کامپایلر آزمایشی که همان زیرمجموعه تأییدشده را پشتیبانی می‌کند: فراخوانی ساده توابع و زنجیره‌های `if` با شرط `==` و آرگومان‌های عددی/رشته‌ای/ثابت. خروجی برای نمونه `aiIdle.qvm` **بایت‌به‌بایت با فایل اصلی یکسان** تولید می‌شود. قبل از نوشتن روی فایل قبلی، خودکار نسخه پشتیبان `.bak` می‌سازد.

> **هشدار:** کامپایلر آزمایشی است. حتماً از فایل‌های اصلی `.qvm` پشتیبان نگه دارید و خروجی را قبل از استفاده نهایی در بازی تست کنید.

## سؤالات متداول

**فرق این با QEditor اصلی چیست؟**
QEditor اصلی یک برنامه ویندوزی با نمای سه‌بعدی است. PyQEditor بخش‌های متنی/داده‌ای آن (اسکریپت، AI، اسلحه، مدل‌ها و ابزار کامپایلر پایتونی) را پوشش می‌دهد؛ ادیت سه‌بعدی نقشه در آن نیست.

**آیا به اینترنت یا نرم‌افزار دیگری نیاز است؟**
خیر. فقط پایتون با Tkinter.

---

## English summary

**PyQEditor** is a free Python/Tkinter reimplementation of the **QEditor** toolkit for **IGI 2: Covert Strike** modding. No third-party dependencies.

- **Script Editor** — `.qsc` editing with keyword highlighting (`keywords.txt`), file tree, find, multi-tab, save-all
- **AI Editor** — form editor for `AIFiles` enemy JSONs (aiCount / aiType / model / weapon / friendly / guardGenerator), tab-indented output matching the original files
- **Models Browser** — searchable 622-model list from `IGIModels.json`, click to copy Model ID
- **Weapons** — editable weapon group JSON tables (`QWeapons/Group`) plus `weaponconfig.qvm` string viewer
- **Compiler / Tools** — QSC syntax checker (real lexer/parser with line:col errors), QVM binary inspector (LOOP format: header, string table, symbolic disassembly) and an **experimental QSC → QVM compiler**. The compiler output was verified byte-for-byte identical against the original `aiIdle.qvm` sample. It supports the verified subset: plain function-call statements and `if` chains with `==` conditions, int/string/constant arguments. Automatic `.bak` backups.

**Run on Windows:** install Python 3.8+ from python.org, then double-click `run.bat` (or `python pyqeditor.py`). Open your QEditor folder via **File → Open QEditor Folder**.

**Disclaimer:** the compiler is experimental — always keep backups of your original `.qvm` files.
