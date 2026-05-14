import React, { useEffect, useState } from "react";
import {
  buildApiUrl,
  confirmPendingAction,
  getIntegrationsStatus,
  searchQuickBooksToolKb,
  selectClarificationOption,
  sendChatMessage,
  uploadSalesFile,
} from "./api";

const SUGGESTED_MESSAGES = [
  "QuickBooks وصل است؟",
  "مشتریا چندتاس و نشونشون بده",
  "حسابا رو بده",
  "سود و زیان این ماه را بده",
  "فایل خروجی رو pdf کن",
];

const TABS = [
  { key: "chat", label: "چت" },
  { key: "upload", label: "آپلود فروش" },
  { key: "integrations", label: "اتصال‌ها" },
];

const AI_OUTPUT_ERROR_MESSAGES = new Set([
  "مدل خروجی معتبر نداد",
  "ابزار انتخاب‌شده معتبر نیست.",
  "ابزار انتخاب‌شده در فاز Read-Only مجاز نیست.",
]);

function App() {
  const [showDebug, setShowDebug] = useState(false);
  const [activeTab, setActiveTab] = useState("chat");
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    {
      id: 1,
      role: "assistant",
      result: {
        type: "text",
        message:
          "در این فاز فقط عملیات Read-Only پشتیبانی می‌شود. گزارش‌های QuickBooks و ابزارهای خروجی Excel را می‌توانید بپرسید.",
      },
      modelJson: null,
      routerDebug: null,
      messageId: null,
    },
  ]);
  const [isSending, setIsSending] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadState, setUploadState] = useState({ loading: false, message: "", type: "" });
  const [integrationsState, setIntegrationsState] = useState({
    loading: false,
    loaded: false,
    error: "",
    items: {},
  });
  const [kbQuery, setKbQuery] = useState("");
  const [kbState, setKbState] = useState({
    loading: false,
    searched: false,
    error: "",
    results: [],
  });

  const appendMessage = (newMessage) => {
    setMessages((current) => [
      ...current,
      {
        id: newMessage.id ?? Date.now() + Math.random(),
        ...newMessage,
      },
    ]);
  };

  const replaceMessage = (messageId, newMessage) => {
    setMessages((current) =>
      current.map((item) => (item.id === messageId ? { ...item, ...newMessage } : item))
    );
  };

  const getHumanErrorMessage = (data) => {
    if (data?.fallback || AI_OUTPUT_ERROR_MESSAGES.has(data?.error)) {
      return "سیستم نتوانست سؤال را تشخیص دهد. لطفاً واضح‌تر بپرسید.";
    }
    if (typeof data?.error === "string" && data.error.includes("Ollama")) {
      return "ارتباط با مدل محلی برقرار نشد. لطفاً Ollama را بررسی کنید.";
    }
    if (data?.error) {
      return data.error;
    }
    return "ارسال پیام انجام نشد. مطمئن شوید backend و Ollama فعال هستند.";
  };

  const loadIntegrations = async () => {
    setIntegrationsState((current) => ({ ...current, loading: true, error: "" }));
    try {
      const response = await getIntegrationsStatus();
      setIntegrationsState({
        loading: false,
        loaded: true,
        error: "",
        items: response.integrations || {},
      });
    } catch {
      setIntegrationsState({
        loading: false,
        loaded: true,
        error: "وضعیت اتصال‌ها خوانده نشد. لطفاً backend را بررسی کنید.",
        items: {},
      });
    }
  };

  useEffect(() => {
    if (activeTab === "integrations" && !integrationsState.loaded && !integrationsState.loading) {
      loadIntegrations();
    }
  }, [activeTab, integrationsState.loaded, integrationsState.loading]);

  const handleSendMessage = async (event) => {
    event.preventDefault();
    const trimmedMessage = message.trim();
    if (!trimmedMessage || isSending) {
      return;
    }

    appendMessage({ role: "user", text: trimmedMessage });
    const loadingMessageId = Date.now() + Math.random();
    appendMessage({
      id: loadingMessageId,
      role: "assistant",
      result: { type: "loading", message: "در حال پردازش..." },
      modelJson: null,
      routerDebug: null,
      messageId: null,
    });

    setMessage("");
    setIsSending(true);

    try {
      const response = await sendChatMessage(trimmedMessage);
      replaceMessage(loadingMessageId, {
        role: "assistant",
        result: response.result,
        modelJson: response.model_json || null,
        routerDebug: response.router_debug || null,
        messageId: response.message_id || null,
      });
    } catch (error) {
      const data = error.response?.data;
      replaceMessage(loadingMessageId, {
        role: "assistant",
        result: { type: "error", message: getHumanErrorMessage(data) },
        modelJson: data?.fallback || null,
        routerDebug: data?.router_debug || null,
        messageId: data?.message_id || null,
      });
    } finally {
      setIsSending(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile || uploadState.loading) {
      return;
    }
    setUploadState({ loading: true, message: "", type: "" });
    try {
      const response = await uploadSalesFile(selectedFile);
      setUploadState({
        loading: false,
        type: "success",
        message: `${response.message} تعداد ردیف: ${response.rows}`,
      });
    } catch (error) {
      const data = error.response?.data;
      setUploadState({
        loading: false,
        type: "error",
        message: data?.error || "آپلود فایل انجام نشد.",
      });
    }
  };

  const handleConfirmAction = async (messageId, actionId, confirm) => {
    replaceMessage(messageId, {
      result: {
        type: "loading",
        message: confirm ? "در حال اجرای عملیات..." : "در حال لغو عملیات...",
      },
    });

    try {
      const response = await confirmPendingAction(actionId, confirm);
      replaceMessage(messageId, { result: response.result, modelJson: null, routerDebug: null });
    } catch {
      replaceMessage(messageId, {
        result: { type: "error", message: "پاسخ تأیید عملیات ثبت نشد." },
      });
    }
  };

  const handleClarificationSelect = async (messageId, dispatcherTool, args = {}) => {
    replaceMessage(messageId, {
      result: {
        type: "loading",
        message: "در حال اجرای گزینه انتخاب‌شده...",
      },
    });

    try {
      const response = await selectClarificationOption(dispatcherTool, args);
      replaceMessage(messageId, {
        role: "assistant",
        result: response.result,
        modelJson: response.model_json || null,
        routerDebug: response.router_debug || null,
        messageId: response.message_id || null,
      });
    } catch (error) {
      const data = error.response?.data;
      replaceMessage(messageId, {
        result: {
          type: "error",
          message: data?.error || "اجرای گزینه انتخاب‌شده انجام نشد.",
        },
      });
    }
  };

  const handleKbSearch = async () => {
    const trimmed = kbQuery.trim();
    if (!trimmed) {
      setKbState({ loading: false, searched: true, error: "عبارت جست‌وجو را بنویسید.", results: [] });
      return;
    }
    setKbState((current) => ({ ...current, loading: true, error: "" }));
    try {
      const response = await searchQuickBooksToolKb(trimmed);
      setKbState({
        loading: false,
        searched: true,
        error: "",
        results: response.results || [],
      });
    } catch {
      setKbState({
        loading: false,
        searched: true,
        error: "جست‌وجوی Tool KB انجام نشد.",
        results: [],
      });
    }
  };

  const renderTable = (result) => (
    <div className="table-wrapper">
      <table>
        <thead>
          <tr>
            {result.columns?.map((column) => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows?.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => (
                <td key={`${rowIndex}-${cellIndex}`}>{String(cell ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const renderFileResult = (result) => (
    <div className="file-result">
      <p className="bubble-text">{result.message}</p>
      {result.file_path ? (
        <>
          <p className="file-path-label">فایل آماده شد:</p>
          <code className="file-path-box">{result.file_path}</code>
        </>
      ) : null}
      {result.download_url ? (
        <a className="download-link" href={buildApiUrl(result.download_url)} target="_blank" rel="noreferrer">
          دانلود فایل
        </a>
      ) : null}
    </div>
  );

  const renderConfirmation = (result, messageId) => (
    <div className="confirmation-card">
      <p className="bubble-text">{result.message}</p>
      {result.summary ? (
        <div className="confirmation-summary">
          {Object.entries(result.summary).map(([key, value]) => (
            <div key={key} className="summary-row">
              <span>{key}</span>
              <strong>{typeof value === "object" ? JSON.stringify(value) : String(value)}</strong>
            </div>
          ))}
        </div>
      ) : null}
      <div className="confirmation-actions">
        <button type="button" className="primary-button" onClick={() => handleConfirmAction(messageId, result.action_id, true)}>
          تأیید و اجرا
        </button>
        <button type="button" className="secondary-button" onClick={() => handleConfirmAction(messageId, result.action_id, false)}>
          لغو
        </button>
      </div>
    </div>
  );

  const renderClarification = (result, messageId) => (
    <div className="clarification-card">
      <p className="bubble-text">{result.message}</p>
      {Array.isArray(result.missing_fields) && result.missing_fields.length > 0 ? (
        <div className="missing-fields">
          {result.missing_fields.map((field) => (
            <span key={field} className="missing-field-chip">
              {field}
            </span>
          ))}
        </div>
      ) : null}
      {Array.isArray(result.options) && result.options.length > 0 ? (
        <div className="clarification-options">
          {result.options.map((option) => (
            <button
              key={`${option.dispatcher_tool}-${option.label}`}
              type="button"
              className="suggestion-button"
              onClick={() => handleClarificationSelect(messageId, option.dispatcher_tool, option.args || {})}
            >
              {option.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );

  const renderWorkflow = (result, messageId) => (
    <div className="workflow-card">
      <p className="bubble-text">{result.message}</p>
      <div className="workflow-steps">
        {result.steps?.map((step, index) => (
          <div key={`${step.tool}-${index}`} className="workflow-step">
            <div className="workflow-head">
              <strong>{step.tool}</strong>
              <span className={`workflow-badge ${step.status}`}>{step.status}</span>
            </div>
            {step.result?.message ? <p className="workflow-message">{step.result.message}</p> : null}
            {step.result?.type === "file" ? renderFileResult(step.result) : null}
            {step.result?.type === "table" ? renderTable(step.result) : null}
            {step.result?.type === "confirmation_required" ? renderConfirmation(step.result, messageId) : null}
            {step.result?.type === "clarification_required" ? renderClarification(step.result, messageId) : null}
          </div>
        ))}
      </div>
    </div>
  );

  const renderAssistantResult = (result, messageId) => {
    if (!result) {
      return <p className="bubble-text">پاسخی دریافت نشد.</p>;
    }
    if (result.type === "table") {
      return renderTable(result);
    }
    if (result.type === "file") {
      return renderFileResult(result);
    }
    if (result.type === "confirmation_required") {
      return renderConfirmation(result, messageId);
    }
    if (result.type === "clarification_required") {
      return renderClarification(result, messageId);
    }
    if (result.type === "workflow") {
      return renderWorkflow(result, messageId);
    }
    if (result.type === "loading") {
      return (
        <div className="bubble-loading">
          <span>{result.message}</span>
          <span className="loading-dots" aria-hidden="true" />
        </div>
      );
    }

    let bubbleClass = "bubble-text";
    if (result.type === "error" || result.type === "invalid_encoding") {
      bubbleClass += " bubble-error";
    }
    if (result.type === "blocked_write_command" || result.type === "known_but_not_implemented") {
      bubbleClass += " bubble-warning";
    }
    if (result.type === "greeting" || result.type === "out_of_scope") {
      bubbleClass += " bubble-muted";
    }

    return (
      <div>
        <p className={bubbleClass}>{result.message}</p>
        {result.type === "known_but_not_implemented" ? (
          <div className="kb-meta-box">
            <div>tool_id: {result.tool_id}</div>
            <div>qbXML: {result.qbxml_endpoint || "-"}</div>
            <div>category: {result.category || "-"}</div>
          </div>
        ) : null}
      </div>
    );
  };

  const isIntegrationActive = (key, item) => {
    if (key === "quickbooks") {
      return Boolean(item?.available && item?.company_open);
    }
    return Boolean(item?.available);
  };

  const renderToolKbSection = () => (
    <section className="panel kb-panel">
      <div className="panel-header">
        <h2>QuickBooks Tool KB</h2>
        <p>برای جست‌وجوی عملیات‌های Read-Only کاتالوگ QuickBooks استفاده می‌شود.</p>
      </div>
      <div className="upload-box">
        <input
          className="chat-input"
          type="text"
          value={kbQuery}
          placeholder="مثلاً: سود و زیان این ماه"
          onChange={(event) => setKbQuery(event.target.value)}
        />
        <button className="primary-button" type="button" onClick={handleKbSearch}>
          {kbState.loading ? "در حال جست‌وجو..." : "جست‌وجو در کاتالوگ"}
        </button>
      </div>
      {kbState.error ? <p className="status-box error">{kbState.error}</p> : null}
      {kbState.results.length > 0 ? (
        <div className="table-wrapper kb-results">
          <table>
            <thead>
              <tr>
                <th>tool_id</th>
                <th>نام</th>
                <th>score</th>
                <th>category</th>
                <th>qbXML</th>
                <th>status</th>
                <th>dispatcher</th>
              </tr>
            </thead>
            <tbody>
              {kbState.results.map((item) => (
                <tr key={item.tool_id}>
                  <td>{item.tool_id}</td>
                  <td>{item.display_name?.fa || item.display_name?.en || "-"}</td>
                  <td>{item.score}</td>
                  <td>{item.category || "-"}</td>
                  <td>{item.qbxml_endpoint || "-"}</td>
                  <td>{item.implemented ? "پیاده‌سازی شده" : "هنوز نشده"}</td>
                  <td>{item.mapped_dispatcher_tool || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {kbState.searched && !kbState.loading && kbState.results.length === 0 && !kbState.error ? (
        <p className="empty-text">نتیجه‌ای در Tool KB پیدا نشد.</p>
      ) : null}
    </section>
  );

  const renderChatTab = () => (
    <section className="panel panel-wide">
      <div className="panel-header">
        <h2>گفت‌وگو با سیستم</h2>
        <p>در این فاز فقط درخواست‌های Read-Only اجرا می‌شوند و هر عملیات نوشتنی به‌صورت امن مسدود می‌شود.</p>
      </div>

      <label className="debug-toggle">
        <input type="checkbox" checked={showDebug} onChange={(event) => setShowDebug(event.target.checked)} />
        <span>نمایش Debug تشخیص NLU</span>
      </label>

      <div className="suggestion-row">
        {SUGGESTED_MESSAGES.map((item) => (
          <button key={item} className="suggestion-button" type="button" onClick={() => setMessage(item)}>
            {item}
          </button>
        ))}
      </div>

      <div className="chat-history">
        {messages.map((item) => (
          <article key={item.id} className={`message-card ${item.role}`}>
            <div className="message-meta">{item.role === "user" ? "شما" : "سیستم"}</div>
            {item.role === "user" ? (
              <p className="bubble-text">{item.text}</p>
            ) : (
              <>
                {renderAssistantResult(item.result, item.id)}
                {showDebug && item.modelJson ? (
                  <details className="debug-box">
                    <summary>نمایش JSON ابزار</summary>
                    <pre>{JSON.stringify(item.modelJson, null, 2)}</pre>
                  </details>
                ) : null}
                {showDebug && item.routerDebug ? (
                  <details className="debug-box">
                    <summary>نمایش Debug NLU</summary>
                    <pre>{JSON.stringify(item.routerDebug, null, 2)}</pre>
                  </details>
                ) : null}
              </>
            )}
          </article>
        ))}
      </div>

      <form className="chat-form" onSubmit={handleSendMessage}>
        <textarea
          className="chat-input"
          rows="3"
          placeholder="مثلاً: مشتریا چندتاس و نشونشون بده"
          value={message}
          disabled={isSending}
          onChange={(event) => setMessage(event.target.value)}
        />
        <button className="primary-button" type="submit" disabled={isSending}>
          {isSending ? "در حال ارسال..." : "ارسال"}
        </button>
      </form>
    </section>
  );

  const renderUploadTab = () => (
    <section className="panel panel-wide">
      <div className="panel-header">
        <h2>آپلود فایل فروش</h2>
        <p>فایل CSV یا XLSX با ستون‌های استاندارد را بارگذاری کنید.</p>
      </div>

      <div className="upload-box">
        <input
          className="file-input"
          type="file"
          accept=".csv,.xlsx"
          onChange={(event) => setSelectedFile(event.target.files?.[0] || null)}
        />
        <button className="primary-button" type="button" onClick={handleUpload}>
          {uploadState.loading ? "در حال آپلود..." : "آپلود فایل فروش"}
        </button>
      </div>

      {selectedFile ? <p className="file-name">فایل انتخاب‌شده: {selectedFile.name}</p> : null}
      {uploadState.message ? <p className={`status-box ${uploadState.type}`}>{uploadState.message}</p> : null}

      <div className="hint-box">
        <p>ستون‌های لازم:</p>
        <code>sale_date | amount | customer_name | product_name</code>
      </div>
    </section>
  );

  const renderIntegrationsTab = () => (
    <section className="panel panel-wide">
      <div className="panel-header panel-header-row">
        <div>
          <h2>اتصال‌ها</h2>
          <p>وضعیت نرم‌افزارهای محلی و ابزار دانش QuickBooks را می‌توانید اینجا ببینید.</p>
        </div>
        <button className="primary-button" type="button" onClick={loadIntegrations}>
          {integrationsState.loading ? "در حال بررسی..." : "بررسی دوباره اتصال‌ها"}
        </button>
      </div>

      {integrationsState.error ? <p className="status-box error">{integrationsState.error}</p> : null}

      <div className="integration-grid">
        {Object.entries(integrationsState.items).map(([key, item]) => (
          <article key={key} className="integration-card">
            <div className="integration-card-head">
              <h3>{item.name}</h3>
              <span className={`integration-badge ${isIntegrationActive(key, item) ? "ok" : "bad"}`}>
                {isIntegrationActive(key, item) ? "فعال" : "غیرفعال"}
              </span>
            </div>
            {!isIntegrationActive(key, item) ? <p className="integration-message error-text">{item.message}</p> : null}
          </article>
        ))}
      </div>

      {renderToolKbSection()}

      {!integrationsState.loading && integrationsState.loaded && Object.keys(integrationsState.items).length === 0 ? (
        <p className="empty-text">اطلاعاتی برای اتصال‌ها دریافت نشد.</p>
      ) : null}
    </section>
  );

  return (
    <main className="page-shell">
      <section className="hero-card">
        <div>
          <p className="eyebrow">نسخه محلی و آفلاین</p>
          <h1>چت با اطلاعات شرکت</h1>
          <p className="intro">
            این نسخه از NLU هیبریدی و Tool KB استفاده می‌کند تا حتی وقتی پیام کاربر شلخته یا ناقص باشد، عملیات Read-Only مناسب
            QuickBooks/Excel شناسایی شود.
          </p>
        </div>
      </section>

      <section className="tabs-shell">
        <div className="tabs-row">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              className={`tab-button ${activeTab === tab.key ? "active" : ""}`}
              onClick={() => setActiveTab(tab.key)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === "chat" ? renderChatTab() : null}
        {activeTab === "upload" ? renderUploadTab() : null}
        {activeTab === "integrations" ? renderIntegrationsTab() : null}
      </section>
    </main>
  );
}

export default App;
