# Chat Company Backend

این پروژه بک‌اند محلی و آفلاین برای چت مدیریتی/حسابداری فارسی و دری است.

در فاز فعلی، تمرکز سیستم روی `Read-Only NLU` است:
- پیام‌های شلخته و عامیانه فارسی/دری را بهتر می‌فهمد
- فقط عملیات خواندنی QuickBooks و Excel را اجرا می‌کند
- درخواست‌های نوشتنی را تشخیص می‌دهد ولی عمداً اجرا نمی‌کند

## فاز Read-Only

در این فاز این دسته پیام‌ها تشخیص داده می‌شوند:
- `greeting`
- `out_of_scope`
- `quickbooks_read_command`
- `excel_read_or_export_command`
- `unclear`
- `blocked_write_command`
- `invalid_encoding`

نمونه رفتار:
- `سلام خوبی` → greeting
- `مشتریا چندتاس و نشونشون بده` → `quickbooks_list_customers`
- `فایل خروجی رو pdf کن` → `excel_export_pdf`
- `برای احمد فاکتور بساز` → `blocked_write_command`

پیام امن برای عملیات نوشتنی:

```text
این عملیات در فاز Read-Only اجرا نمی‌شود و نیاز به فاز تأیید و اجرای امن دارد.
```

## ساختار مهم

```text
backend/
  main.py
  db.py
  requirements.txt
  README.md
  tools_catalog.txt
  quickbooks_tools_catalog.json
  ai/
    alias_catalog.py
    clarification.py
    confidence.py
    entity_extractor.py
    hybrid_intent_router.py
    intent_router.py
    learning_log.py
    message_type_classifier.py
    read_only_training_catalog.py
    read_only_training_data.py
    semantic_index.py
    text_normalizer.py
  integrations/
  services/
  tests/
    test_nlu_router.py
    test_read_only_nlu.py
```

## اجرای پروژه در ویندوز

### Backend

```powershell
cd D:\mersadsystem\chat-company\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

### Ollama

```powershell
ollama serve
ollama run qwen2.5:3b-instruct
```

### Frontend

```powershell
cd D:\mersadsystem\chat-company\frontend
npm install
npm run dev
```

آدرس‌ها:
- Swagger: `http://127.0.0.1:8000/docs`
- Frontend: `http://127.0.0.1:5173`

## معماری Read-Only NLU

مسیر تشخیص پیام:

```text
Raw message
-> text_normalizer
-> message_type_classifier
-> rule-based matching
-> alias / RapidFuzz matching
-> semantic matching (اختیاری)
-> confidence scoring
-> clarification if needed
-> LLM fallback only if needed
-> safe dispatcher
```

### فایل‌های اصلی NLU

- `ai/text_normalizer.py`
  متن فارسی/دری را نرمال می‌کند، اعداد را یکدست می‌کند، typoها و عبارت‌های عامیانه را اصلاح می‌کند.
- `ai/message_type_classifier.py`
  قبل از tool matching، نوع پیام را تشخیص می‌دهد تا سلام و پیام بی‌ربط وارد QuickBooks/Excel نشوند.
- `ai/read_only_training_catalog.py`
  کاتالوگ ابزارهای مجاز Read-Only و مثال‌های پایه را نگه می‌دارد.
- `ai/read_only_training_data.py`
  مثال‌های ساخت‌یافته آموزشی را برای regression و توسعه بعدی می‌سازد.
- `ai/hybrid_intent_router.py`
  router اصلی Read-Only است.
- `ai/learning_log.py`
  تصمیم‌های NLU را برای active learning ذخیره می‌کند.

## ابزارهای Read-Only پشتیبانی‌شده

### QuickBooks

- وضعیت اتصال
- اطلاعات کمپنی فایل
- لیست مشتری‌ها
- لیست فروشنده‌ها
- لیست حساب‌ها
- لیست کالاها
- فاکتورهای باز
- بیل‌های پرداخت‌نشده
- سود و زیان
- بیلنس شیت
- فروش بر اساس مشتری
- فروش بر اساس کالا
- وضعیت موجودی
- خروجی مشتری‌ها و فروشنده‌ها به Excel

### Excel

- باز کردن آخرین فایل خروجی
- فرمت کردن آخرین فایل خروجی
- ساخت table
- ساخت summary sheet
- ساخت chart
- export PDF
- pivot-like summary
- نمایش/دانلود آخرین فایل خروجی

## چرا عملیات نوشتنی مسدود هستند؟

در این فاز ما فقط روی فهم درست پیام و اجرای امن عملیات خواندنی کار می‌کنیم.

بنابراین این دسته درخواست‌ها فقط تشخیص داده می‌شوند و اجرا نمی‌شوند:
- ساخت مشتری
- ساخت حساب
- ساخت فاکتور
- دریافت پول
- انتقال بین حساب‌ها
- تغییر موجودی
- هر نوع create / update / delete / transfer / payment

## Confidence و Clarification

- Greeting هیچ‌وقت نباید QuickBooks یا Excel صدا بزند.
- اگر confidence پایین باشد، سیستم clarification برمی‌گرداند.
- اگر متن خراب یا encoding نامعتبر باشد، از کاربر می‌خواهد پیام را دوباره بفرستد.
- اگر پیام شبیه گزارش QuickBooks باشد ولی نوع گزارش نامشخص باشد، سؤال تکمیلی می‌پرسد.
- اگر عملیات Excel درخواست شود ولی فایل خروجی موجود نباشد، پیام واضح برمی‌گرداند.

## Ambiguous Report Handling

برای گزارش‌های مبهم، سیستم دیگر حدس تصادفی نمی‌زند.

نمونه‌ها:
- `گزارش فروش`:
  clarification می‌دهد و گزینه‌هایی مثل
  `فروش بر اساس مشتری`
  `فروش بر اساس کالا`
  `فروش بر اساس نماینده فروش`
  `رسیدهای فروش`
  را نشان می‌دهد.
- `فروش بر اساس مشتری`:
  مستقیم به `quickbooks_report_sales_by_customer` می‌رود.
- `فروش بر اساس کالا`:
  مستقیم به `quickbooks_report_sales_by_item` می‌رود.
- `گزارش انبار`:
  clarification می‌دهد.
- `موجودی انبار`:
  مستقیم به `quickbooks_report_inventory_stock_status` می‌رود.

### اضافه کردن report hint جدید

1. فایل `agent/report_hint_catalog.py` را باز کنید.
2. در `REPORT_HINT_GROUPS` گروه جدید یا trigger جدید اضافه کنید.
3. برای هر گزینه:
   - `tool_id`
   - `dispatcher_tool`
   - `label`
   را مشخص کنید.

### map کردن tool_id به dispatcher

اگر Tool KB یک `tool_id` را پیدا می‌کند ولی backend باید tool دیگری را اجرا کند:

1. فایل `agent/tool_implementation_map.py` را باز کنید.
2. `tool_id` را به `dispatcher_tool` مناسب map کنید.

مثال:

```python
"qb_inventory_stock_status_report": "quickbooks_report_inventory_stock_status"
```

## لاگ‌ها

فایل‌های لاگ:
- `data/logs/nlu_learning.jsonl`
- `data/logs/nlu_feedback.jsonl`
- `data/logs/audit.log`

در `nlu_learning.jsonl` این موارد ذخیره می‌شوند:
- متن اصلی
- متن نرمال‌شده
- نوع پیام
- tool انتخاب‌شده
- confidence
- source
- entityهای استخراج‌شده
- نوع نتیجه

فایل‌ها با `utf-8` و `ensure_ascii=False` نوشته می‌شوند تا متن فارسی به `????` تبدیل نشود.

## اضافه کردن مثال جدید

### اضافه کردن alias

1. فایل `ai/read_only_training_catalog.py` را باز کنید.
2. tool مناسب را پیدا کنید.
3. عبارت جدید را به `aliases` همان tool اضافه کنید.

### اضافه کردن مثال آموزشی ساخت‌یافته

1. فایل `ai/read_only_training_data.py` را باز کنید.
2. در صورت نیاز مثال خاص را مستقیم اضافه کنید یا catalog را توسعه دهید.

## تست‌ها

### Compile check

```powershell
cd D:\mersadsystem\chat-company
backend\.venv\Scripts\python -m compileall backend\main.py backend\ai backend\integrations backend\services
```

### تست NLU

```powershell
cd D:\mersadsystem\chat-company
backend\.venv\Scripts\python -m pytest backend\tests\test_read_only_nlu.py
backend\.venv\Scripts\python -m pytest backend\tests\test_nlu_router.py
```

### Frontend build

```powershell
cd D:\mersadsystem\chat-company\frontend
npm run build
```

### پیام‌های تست پیشنهادی

- `سلام خوبی`
- `مشتریا چندتاس و نشونشون بده`
- `حسابا رو بده`
- `فاکتورای بازو نشون بده`
- `شود و زیان این ماخ رو بده`
- `زیان و سودو که این ماه است بده`
- `اکسلو مرتب کن جدولش کن`
- `فایل خروجی رو pdf کن`
- `مشتریپ و فروشده رو اکشل کن بعد پی دی اف کو`
- `حساب بساز`
- `برای احمد فاکتور بساز`
- `از احمد ۵۰۰۰ رسید شد`
- `از صندوق به بانک ۲۰ هزار انتقال بده`

## QuickBooks Read-Only Real Tools

The following QuickBooks read-only tools now have real qbXML implementations in `integrations/quickbooks_tools.py`:

- `quickbooks_list_bills` via `BillQueryRq`
- `quickbooks_list_sales_receipts` via `SalesReceiptQueryRq`
- `quickbooks_list_payments` via `ReceivePaymentQueryRq`
- `quickbooks_list_purchase_orders` via `PurchaseOrderQueryRq`
- `quickbooks_list_estimates` via `EstimateQueryRq`
- `quickbooks_list_journal_entries` via `JournalEntryQueryRq`
- `quickbooks_list_inventory_items` via `ItemInventoryQueryRq`
- `quickbooks_report_general_ledger` via `GeneralDetailReportQueryRq`
- `quickbooks_report_transaction_list_by_date` via `GeneralDetailReportQueryRq`
- `quickbooks_get_customer_balance` via `CustomerQueryRq`
- `quickbooks_get_vendor_balance` via `VendorQueryRq`

These are all read-only. If QuickBooks Desktop or the installed SDK does not support a request, backend returns a clear Persian error instead of faking success.

## Ambiguous Report Handling

The read-only router now uses clarification options for generic report requests instead of guessing:

- `گزارش فروش` -> asks whether the user wants sales by customer, sales by item, sales by rep, or sales receipts
- `گزارش خرید` -> asks whether the user wants purchase by vendor or purchase by item
- `گزارش مانده` -> asks whether the user wants customer balance summary, vendor balance summary, or trial balance
- `گزارش انبار` -> asks whether the user wants stock status, inventory valuation, or inventory items

Direct requests still execute immediately:

- `فروش بر اساس مشتری`
- `فروش بر اساس کالا`
- `خرید بر اساس فروشنده`
- `خرید بر اساس کالا`
- `تراز آزمایشی`
- `گزارش تغییرات`

To add a new clarification path:

1. Add the options to `backend/agent/report_hint_catalog.py`
2. Map the catalog `tool_id` to a dispatcher tool in `backend/agent/tool_implementation_map.py`
3. Add routing examples in `backend/ai/read_only_training_catalog.py`
4. Add regression coverage in `backend/tests/`

## QuickBooks Tool Knowledge Base

برای fallback بهترِ عملیات‌های Read-Only، یک کاتالوگ ابزار QuickBooks به پروژه اضافه شده است.

فایل‌های کاتالوگ:
- `backend/data/tool_catalog/quickbooks_read_only_catalog.json`
- `backend/data/tool_catalog/quickbooks_read_only_catalog.md`

ماژول اصلی:
- `backend/agent/tool_kb.py`

این لایه وقتی به‌کار می‌آید که NLU مستقیم ابزار QuickBooks را با اطمینان پیدا نکند. در این حالت:
1. متن normalize می‌شود
2. روی نام عملیات، aliasها، توضیحات و `qbxml_endpoint` جست‌وجو انجام می‌شود
3. اگر عملیات map شده و پیاده‌سازی‌شده باشد، به dispatcher واقعی route می‌شود
4. اگر شناخته شود ولی پیاده‌سازی نشده باشد، پیام شفاف برمی‌گردد

### mapping ابزارهای کاتالوگ

فایل:
- `backend/agent/tool_implementation_map.py`

این فایل `tool_id`های کاتالوگ را به ابزارهای واقعی backend map می‌کند.

### جست‌وجوی API

```powershell
GET /api/tool-kb/quickbooks/read/search?q=سود و زیان این ماه
```

### تست Tool KB

```powershell
cd D:\mersadsystem\chat-company
backend\.venv\Scripts\python -m pytest backend\tests\test_quickbooks_tool_kb.py
```

## تنظیمات اختیاری

- `NLU_DEBUG=false`
- `ENABLE_LLM_FALLBACK=true`

Dependencyهای semantic/ML اختیاری هستند و اگر نصب نباشند، برنامه همچنان اجرا می‌شود.
