# QuickBooks Read-Only Tool Catalog

نسخه: `2026-04-29-fixed`  
تعداد عملیات: **55**

## هدف
این فایل برای Tool-RAG/Agent Fallback ساخته شده تا اگر NLU دستور کاربر را مستقیم نشناخت، در کاتالوگ عملیات‌های خواندنی QuickBooks جستجو کند.

## لیست عملیات

### 1. `qb_company_info_get`
- نام: دریافت اطلاعات شرکت / Get Company Info
- دسته: Status/Metadata
- پلتفرم: both
- qbXML: `CompanyQueryRq`
- REST: `GET /companyinfo/{id}`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 2. `qb_preferences_get`
- نام: دریافت تنظیمات QuickBooks / Get Preferences
- دسته: Status/Metadata
- پلتفرم: both
- qbXML: `PreferencesQueryRq`
- REST: `GET /preferences/{id}`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 3. `qb_connection_status`
- نام: بررسی اتصال QuickBooks / Check QuickBooks Connection
- دسته: Status/Metadata
- پلتفرم: desktop_only
- qbXML: `None`
- REST: `None`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 4. `qb_exchange_rates_read`
- نام: دریافت نرخ ارزها / Read Exchange Rates
- دسته: Status/Metadata
- پلتفرم: online_only
- qbXML: `None`
- REST: `query ExchangeRate`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 5. `qb_customers_read`
- نام: لیست مشتری‌ها / List Customers
- دسته: List Query
- پلتفرم: both
- qbXML: `CustomerQueryRq`
- REST: `query Customer`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 6. `qb_vendors_read`
- نام: لیست فروشنده‌ها / List Vendors
- دسته: List Query
- پلتفرم: both
- qbXML: `VendorQueryRq`
- REST: `query Vendor`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 7. `qb_accounts_read`
- نام: لیست حساب‌ها / List Accounts
- دسته: List Query
- پلتفرم: both
- qbXML: `AccountQueryRq`
- REST: `query Account`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 8. `qb_items_read`
- نام: لیست آیتم‌ها/کالاها / List Items
- دسته: List Query
- پلتفرم: both
- qbXML: `ItemQueryRq`
- REST: `query Item`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 9. `qb_inventory_items_read`
- نام: لیست آیتم‌های انبار / List Inventory Items
- دسته: List Query
- پلتفرم: both
- qbXML: `ItemInventoryQueryRq`
- REST: `query Item`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 10. `qb_employees_read`
- نام: لیست کارمندان / List Employees
- دسته: List Query
- پلتفرم: both
- qbXML: `EmployeeQueryRq`
- REST: `query Employee`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 11. `qb_classes_read`
- نام: لیست کلاس‌ها / List Classes
- دسته: List Query
- پلتفرم: both
- qbXML: `ClassQueryRq`
- REST: `query Class`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 12. `qb_terms_read`
- نام: لیست شرایط پرداخت / List Terms
- دسته: List Query
- پلتفرم: both
- qbXML: `TermsQueryRq`
- REST: `query Term`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 13. `qb_payment_methods_read`
- نام: لیست روش‌های پرداخت / List Payment Methods
- دسته: List Query
- پلتفرم: both
- qbXML: `PaymentMethodQueryRq`
- REST: `query PaymentMethod`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 14. `qb_sales_reps_read`
- نام: لیست نمایندگان فروش / List Sales Reps
- دسته: List Query
- پلتفرم: both
- qbXML: `SalesRepQueryRq`
- REST: `query SalesRep`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 15. `qb_customer_types_read`
- نام: لیست نوع مشتری / List Customer Types
- دسته: List Query
- پلتفرم: both
- qbXML: `CustomerTypeQueryRq`
- REST: `query CustomerType`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 16. `qb_vendor_types_read`
- نام: لیست نوع فروشنده / List Vendor Types
- دسته: List Query
- پلتفرم: desktop_only
- qbXML: `VendorTypeQueryRq`
- REST: `None`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 17. `qb_price_levels_read`
- نام: لیست سطح قیمت / List Price Levels
- دسته: List Query
- پلتفرم: desktop_only
- qbXML: `PriceLevelQueryRq`
- REST: `None`
- فیلترها: NameFilter, ActiveStatus, FromModifiedDate, ToModifiedDate
- alias: -

### 18. `qb_invoices_read`
- نام: خواندن فاکتورها / List/Read Invoices
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `InvoiceQueryRq`
- REST: `query Invoice`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: فاکتورها, فاکتورهای باز, invoice

### 19. `qb_sales_receipts_read`
- نام: خواندن رسیدهای فروش / List/Read Sales Receipts
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `SalesReceiptQueryRq`
- REST: `query SalesReceipt`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: رسید فروش, sales receipt

### 20. `qb_receive_payments_read`
- نام: خواندن دریافت‌های مشتری / List/Read Receive Payments
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `ReceivePaymentQueryRq`
- REST: `query Payment`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: دریافت پول, رسید مشتری, payment list

### 21. `qb_credit_memos_read`
- نام: خواندن Credit Memo / List/Read Credit Memos
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `CreditMemoQueryRq`
- REST: `query CreditMemo`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: credit memo, اعتبار مشتری

### 22. `qb_estimates_read`
- نام: خواندن Estimate/Quotation / List/Read Estimates
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `EstimateQueryRq`
- REST: `query Estimate`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: پیشنهاد قیمت, estimate, quotation

### 23. `qb_sales_orders_read`
- نام: خواندن Sales Orders / List/Read Sales Orders
- دسته: Transaction Query
- پلتفرم: desktop_only
- qbXML: `SalesOrderQueryRq`
- REST: `None`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: sales order, سفارش فروش

### 24. `qb_bills_read`
- نام: خواندن Billها / List/Read Bills
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `BillQueryRq`
- REST: `query Bill`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: بیل‌ها, بل‌ها, بدهی فروشنده

### 25. `qb_bill_payments_read`
- نام: خواندن پرداخت Bill / List/Read Bill Payments
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `BillPaymentCheckQueryRq`
- REST: `query BillPayment`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: پرداخت بیل, bill payment

### 26. `qb_purchase_orders_read`
- نام: خواندن Purchase Order / List/Read Purchase Orders
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `PurchaseOrderQueryRq`
- REST: `query PurchaseOrder`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: سفارش خرید, purchase order

### 27. `qb_item_receipts_read`
- نام: خواندن Item Receipt / List/Read Item Receipts
- دسته: Transaction Query
- پلتفرم: desktop_only
- qbXML: `ItemReceiptQueryRq`
- REST: `None`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: رسید کالا, item receipt

### 28. `qb_checks_read`
- نام: خواندن Checkها / List/Read Checks
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `CheckQueryRq`
- REST: `query Check`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: چک‌ها, checks

### 29. `qb_deposits_read`
- نام: خواندن Depositها / List/Read Deposits
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `DepositQueryRq`
- REST: `query Deposit`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: واریزی‌ها, deposit

### 30. `qb_journal_entries_read`
- نام: خواندن Journal Entry / List/Read Journal Entries
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `JournalEntryQueryRq`
- REST: `query JournalEntry`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: سند حسابداری, journal

### 31. `qb_transfers_read`
- نام: خواندن Transferها / List/Read Transfers
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `TransferQueryRq`
- REST: `query Transfer`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: انتقالات, transfer

### 32. `qb_credit_card_charges_read`
- نام: خواندن Credit Card Charge / List/Read Credit Card Charges
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `CreditCardChargeQueryRq`
- REST: `query CreditCardCharge`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: خرج کارت اعتباری

### 33. `qb_time_tracking_read`
- نام: خواندن Time Tracking / List/Read Time Tracking
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `TimeTrackingQueryRq`
- REST: `query TimeActivity`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: زمان کار, time tracking

### 34. `qb_generic_transactions_read`
- نام: جستجوی عمومی تراکنش‌ها / Generic Transaction Query
- دسته: Transaction Query
- پلتفرم: both
- qbXML: `TransactionQueryRq`
- REST: `query TransactionList`
- فیلترها: TxnID, RefNumber, DateRangeFilter, EntityFilter, AccountFilter, ModifiedDateRangeFilter
- alias: تراکنش‌ها, تمام اسناد, transaction list

### 35. `qb_profit_and_loss_report`
- نام: گزارش سود و زیان / Profit and Loss Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/ProfitAndLoss`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: سود و زیان, مفاد و ضرر, P&L

### 36. `qb_balance_sheet_report`
- نام: بیلنس شیت / Balance Sheet Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/BalanceSheet`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: بیلنس شیت, ترازنامه

### 37. `qb_trial_balance_report`
- نام: تراز آزمایشی / Trial Balance Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/TrialBalance`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: trial balance, تراز آزمایشی

### 38. `qb_general_ledger_report`
- نام: دفتر کل / General Ledger Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralDetailReportQueryRq`
- REST: `GET /reports/GeneralLedger`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: دفتر کل, general ledger

### 39. `qb_open_invoices_report`
- نام: فاکتورهای باز / Open Invoices Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralDetailReportQueryRq`
- REST: `GET /reports/AgedReceivables/OpenInvoices`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: فاکتورهای باز, فاکتور پرداخت نشده

### 40. `qb_unpaid_bills_report`
- نام: بیل‌های پرداخت‌نشده / Unpaid Bills Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralDetailReportQueryRq`
- REST: `GET /reports/AgedPayables/UnpaidBills`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: بیل پرداخت نشده, بل پرداخت نشده

### 41. `qb_sales_by_customer_report`
- نام: فروش بر اساس مشتری / Sales by Customer Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/CustomerSales`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: فروش مشتری, sales by customer

### 42. `qb_sales_by_item_report`
- نام: فروش بر اساس کالا / Sales by Item Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/ItemSales`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: فروش کالا, sales by item

### 43. `qb_sales_by_rep_report`
- نام: فروش بر اساس نماینده / Sales by Rep Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/SalesByRep`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: فروش نماینده

### 44. `qb_customer_balance_report`
- نام: مانده مشتریان / Customer Balance Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/CustomerBalance`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: مانده مشتری, بدهی مشتریان

### 45. `qb_vendor_balance_report`
- نام: مانده فروشندگان / Vendor Balance Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/VendorBalance`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: مانده فروشنده, بدهی فروشنده

### 46. `qb_inventory_valuation_report`
- نام: ارزش‌گذاری انبار / Inventory Valuation Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/InventoryValuationSummary`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: ارزش انبار, inventory valuation

### 47. `qb_inventory_stock_status_report`
- نام: وضعیت موجودی انبار / Inventory Stock Status Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/InventoryStockStatus`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: وضعیت موجودی, کمبود موجودی

### 48. `qb_cash_flow_report`
- نام: گزارش جریان نقدی / Cash Flow Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralSummaryReportQueryRq`
- REST: `GET /reports/CashFlow`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: جریان نقدی, cash flow

### 49. `qb_transaction_list_report`
- نام: لیست تراکنش‌ها / Transaction List Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralDetailReportQueryRq`
- REST: `GET /reports/TransactionList`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: لیست تراکنش, transaction list

### 50. `qb_audit_trail_report`
- نام: گزارش Audit Trail / Audit Trail Report
- دسته: Report
- پلتفرم: both
- qbXML: `GeneralDetailReportQueryRq`
- REST: `GET /reports/AuditTrail`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: audit trail, ردیابی تغییرات

### 51. `qb_payroll_summary_report`
- نام: خلاصه Payroll / Payroll Summary Report
- دسته: Report
- پلتفرم: desktop_only
- qbXML: `PayrollSummaryReportQueryRq`
- REST: `None`
- فیلترها: from_date, to_date, ReportBasis, SummarizeColumnsBy, AccountFilter, EntityFilter
- alias: payroll, حقوق و معاش

### 52. `qb_cdc_read`
- نام: خواندن تغییرات اخیر CDC / Change Data Capture
- دسته: Sync/CDC
- پلتفرم: online_only
- qbXML: `None`
- REST: `GET /cdc`
- فیلترها: ActiveStatus, NameFilter, DateRangeFilter
- alias: -

### 53. `qb_attachments_read`
- نام: خواندن پیوست‌ها / Read Attachments
- دسته: Attachment
- پلتفرم: online_only
- qbXML: `None`
- REST: `query Attachable`
- فیلترها: ActiveStatus, NameFilter, DateRangeFilter
- alias: -

### 54. `qb_tax_codes_read`
- نام: لیست کدهای مالیات / Read Tax Codes
- دسته: List Query
- پلتفرم: both
- qbXML: `SalesTaxCodeQueryRq`
- REST: `query TaxCode`
- فیلترها: ActiveStatus, NameFilter, DateRangeFilter
- alias: -

### 55. `qb_budgets_read`
- نام: خواندن Budgetها / Read Budgets
- دسته: Other
- پلتفرم: online_only
- qbXML: `None`
- REST: `query Budget`
- فیلترها: ActiveStatus, NameFilter, DateRangeFilter
- alias: -

## پرامپت کوتاه استفاده در پروژه
از این کاتالوگ به عنوان Tool Knowledge Base استفاده کن. اگر NLU دستور QuickBooks خواندنی را پیدا نکرد، پیام را normalize کن، سپس با RapidFuzz/embedding روی display_name, description, aliases و qbxml_endpoint جستجو کن. اگر عملیات پیدا شد و در implementation map موجود بود اجرا کن؛ اگر نه، پیام بده که عملیات شناسایی شد اما هنوز پیاده‌سازی نشده است.
