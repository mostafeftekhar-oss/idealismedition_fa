# آرشیو خودکار و دوزبانه ایده‌آلیسم آلمانی (فارسی)

این مخزن طوری تنظیم شده که **بدون نیاز به کامپیوتر و کاملاً رایگان** روی **GitHub Actions** اجرا شود.

## راه‌اندازی فقط با گوشی (۵ قدم)

1. در سایت GitHub یک مخزن (Repository) رایگان جدید بسازید.
2. فایل‌های همین بسته را داخل مخزن آپلود کنید (یا از حالت Desktop site مرورگر گوشی آپلود کنید).
3. از مسیر **Settings → Secrets and variables → Actions → New repository secret**:
   - نام: `LLM_API_KEY`
   - مقدار: **کلید جدید** خودتان از Google AI Studio (کلید قبلی که در چت ارسال شد را حتماً حذف کنید).
4. از مسیر **Settings → Actions → General → Workflow permissions** گزینه **Read and write permissions** را فعال و ذخیره کنید.
5. از تب **Actions** روی **Auto Translate Philosophy (Free Tier)** بزنید و دکمه **Run workflow** را بزنید.

از این به بعد، برنامه هر روز به‌طور خودکار ادامه کتاب‌ها را ترجمه و ذخیره می‌کند و با فعال‌کردن **Settings → Pages** روی پوشه `docs` (یا ریشه مخزن)، سایت دوزبانه شما هم همیشه به‌روز خواهد بود.

## اعتبار و مجوز
متون اصلی برگرفته از [Edition Deutscher Idealismus](https://www.idealismedition.com/) (تهیه‌شده توسط Giuliano Infantino) — داده‌های اصلی تحت مجوز **CC BY 4.0**.
