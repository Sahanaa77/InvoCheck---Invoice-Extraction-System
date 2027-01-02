
import { useEffect, useState } from 'react'
import {
  Activity, AlertCircle, ArrowDownToLine, ArrowLeft,
  CheckCircle2, ChevronRight, Clock3, FileCheck2,
  FileClock, FileText, LayoutDashboard, LoaderCircle,
  RefreshCw, ShieldCheck, UploadCloud, XCircle,
} from 'lucide-react'
import './App.css'

const EMPTY = {
  vendor: '',
  buyer: '',
  invoice_number: '',
  invoice_date: '',
  subtotal: 0,
  tax_amount: 0,
  grand_total: 0,
  line_items: [],
}

function money(value) {
  const number = Number(value)
  return Number.isFinite(number)
    ? `â‚¹${number.toLocaleString('en-IN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`
    : 'â€”'
}

function statusOf(validation) {
  const value = String(
    validation?.validation_status || validation?.status || ''
  ).toLowerCase()

  if (['passed', 'valid', 'success'].includes(value)) return 'passed'
  if (['needs_review', 'warning'].includes(value)) return 'review'
  if (['failed', 'invalid'].includes(value)) return 'failed'

  return 'unknown'
}

function Status({ value }) {
  const status = statusOf({ status: value })

  const labels = {
    passed: 'Validated',
    review: 'Needs review',
    failed: 'Failed',
    unknown: value || 'Unknown',
  }

  const Icon = status === 'passed'
    ? CheckCircle2
    : status === 'failed'
      ? XCircle
      : AlertCircle

  return (
    <span className={`status status-${status}`}>
      <Icon size={14} />
      {labels[status]}
    </span>
  )
}

function App() {
  const [page, setPage] = useState('dashboard')
  const [invoices, setInvoices] = useState([])
  const [total, setTotal] = useState(0)
  const [selected, setSelected] = useState(null)
  const [revisions, setRevisions] = useState([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [message, setMessage] = useState('')
  const [warning, setWarning] = useState('')
  const [error, setError] = useState('')
  const [file, setFile] = useState(null)
  const [editText, setEditText] = useState('')
  const [saving, setSaving] = useState(false)

  async function api(url, options = {}) {
    const response = await fetch(url, options)
    const data = await response.json().catch(() => ({}))

    if (!response.ok) {
      throw new Error(
        data.detail || data.message || `Request failed (${response.status})`
      )
    }

    return data
  }

  async function loadInvoices() {
    setLoading(true)
    setError('')

    try {
      const data = await api('/api/invoices?limit=100')
      setInvoices(data.invoices || [])
      setTotal(data.total || 0)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  // Initial invoice loading.
  // This effect uses its own request so it does not depend on
  // component functions that change between renders.
  useEffect(() => {
    let cancelled = false

    async function initialLoad() {
      try {
        const response = await fetch('/api/invoices?limit=100')
        const data = await response.json().catch(() => ({}))

        if (!response.ok) {
          throw new Error(
            data.detail || data.message ||
            `Request failed (${response.status})`
          )
        }

        if (!cancelled) {
          setInvoices(data.invoices || [])
          setTotal(data.total || 0)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message)
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    initialLoad()

    return () => {
      cancelled = true
    }
  }, [])

  async function openInvoice(id) {
    setError('')
    setMessage('')

    try {
      const data = await api(`/api/invoices/${id}`)
      const record = data.invoice

      setSelected(record)
      setEditText(JSON.stringify(record.invoice || EMPTY, null, 2))
      setPage('review')

      try {
        const history = await api(`/api/invoices/${id}/revisions`)
        setRevisions(history.revisions || [])
      } catch {
        setRevisions([])
      }
    } catch (err) {
      setError(err.message)
    }
  }

  async function uploadInvoice(event) {
    event.preventDefault()

    if (!file) {
      setError('Please select a PDF invoice first.')
      return
    }

    setUploading(true)
    setError('')
    setMessage('')
    setWarning('')

    try {
      const body = new FormData()
      body.append('file', file)

      const data = await api('/api/invoices/upload', {
        method: 'POST',
        body,
      })

      if (data.duplicate) {
        setMessage(
          'This exact PDF was already processed. The existing record was retrieved.'
        )
      } else if (data.possible_duplicate) {
        setWarning(
          `Possible duplicate detected. This PDF was saved separately, but another record has the same seller GSTIN and invoice number. Previous file: ${data.matching_source_file || 'Unknown'}`
        )
      } else {
        setMessage('Invoice uploaded and processed successfully.')
      }

      setFile(null)
      await loadInvoices()
      await openInvoice(data.invoice_id)

      // Restore upload result after openInvoice clears notifications.
      if (data.duplicate) {
        setMessage(
          'This exact PDF was already processed. The existing record was retrieved.'
        )
      } else if (data.possible_duplicate) {
        setWarning(
          `Possible duplicate detected. This PDF was saved separately, but another record has the same seller GSTIN and invoice number. Previous file: ${data.matching_source_file || 'Unknown'}`
        )
      } else {
        setMessage('Invoice uploaded and processed successfully.')
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setUploading(false)
    }
  }

  async function saveCorrections() {
    if (!selected) return

    let invoice

    try {
      invoice = JSON.parse(editText)
    } catch {
      setError('The invoice JSON is invalid. Please correct the formatting.')
      return
    }

    if (!invoice || typeof invoice !== 'object' || Array.isArray(invoice)) {
      setError('Invoice data must be a JSON object.')
      return
    }

    setSaving(true)
    setError('')
    setMessage('')

    try {
      await api(`/api/invoices/${selected.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ invoice }),
      })

      setMessage('Invoice corrections saved and revalidated.')
      await loadInvoices()
      await openInvoice(selected.id)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function exportInvoice() {
    if (!selected) return

    try {
      const response = await fetch(`/api/invoices/${selected.id}/export`)

      if (!response.ok) {
        throw new Error('Export failed.')
      }

      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')

      anchor.href = url
      anchor.download = `invocheck_${selected.id}.json`
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()

      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err.message)
    }
  }

  const passed = invoices.filter(
    item => statusOf(item.validation) === 'passed'
  ).length

  const review = invoices.filter(
    item => statusOf(item.validation) === 'review'
  ).length

  const failed = invoices.filter(
    item => statusOf(item.validation) === 'failed'
  ).length

  const currentInvoice = selected?.invoice || {}
  const validation = selected?.validation || {}

  const checks = Array.isArray(validation.checks)
    ? validation.checks
    : []

  const validationStatus =
    validation.validation_status || validation.status

  function navigate(next) {
    setPage(next)
    setError('')
    setMessage('')
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <FileCheck2 size={23} />
          </div>
          <div>
            <strong>InvoCheck</strong>
            <span>INVOICE INTELLIGENCE</span>
          </div>
        </div>

        <div className="nav-label">WORKSPACE</div>

        <nav>
          <button
            className={page === 'dashboard' ? 'nav-item active' : 'nav-item'}
            onClick={() => navigate('dashboard')}
          >
            <LayoutDashboard size={18} /> Dashboard
          </button>

          <button
            className={page === 'invoices' ? 'nav-item active' : 'nav-item'}
            onClick={() => {
              navigate('invoices')
              loadInvoices()
            }}
          >
            <FileText size={18} /> All invoices
          </button>

          <button
            className={page === 'upload' ? 'nav-item active' : 'nav-item'}
            onClick={() => navigate('upload')}
          >
            <UploadCloud size={18} /> Upload invoice
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="system-card">
            <span className="system-dot" />
            <div>
              <strong>Local processing</strong>
              <small>Private workspace</small>
            </div>
          </div>
          <div className="sidebar-footer">InvoCheck Â· Version 1.0</div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <ChevronRight size={15} />
            <strong>
              {page === 'review'
                ? 'Invoice review'
                : page === 'upload'
                  ? 'Upload invoice'
                  : page === 'invoices'
                    ? 'All invoices'
                    : 'Dashboard'}
            </strong>
          </div>

          <button
            className="icon-button"
            title="Refresh invoices"
            onClick={loadInvoices}
          >
            <RefreshCw size={17} />
          </button>
        </header>

        <div className="page-content">
          {error && (
            <div className="alert alert-error">
              <AlertCircle size={18} />
              {error}
              <button onClick={() => setError('')}>
                <XCircle size={17} />
              </button>
            </div>
          )}

          {message && (
            <div className="alert alert-success">
              <CheckCircle2 size={18} />
              {message}
              <button onClick={() => setMessage('')}>
                <XCircle size={17} />
              </button>
            </div>
          )}

          {warning && (
            <div className="alert alert-warning">
              <AlertCircle size={18} />
              {warning}
              <button onClick={() => setWarning('')}>
                <XCircle size={17} />
              </button>
            </div>
          )}

          {page === 'dashboard' && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">OVERVIEW</div>
                  <h1>Dashboard</h1>
                  <p>Monitor invoice processing and verification activity.</p>
                </div>

                <button
                  className="primary-button"
                  onClick={() => navigate('upload')}
                >
                  <UploadCloud size={17} /> Upload invoice
                </button>
              </div>

              <section className="stats-grid">
                <StatCard
                  icon={FileText}
                  label="Total invoices"
                  value={total}
                  note="Processed records"
                  color="blue"
                />
                <StatCard
                  icon={CheckCircle2}
                  label="Validated"
                  value={passed}
                  note="Passed validation"
                  color="green"
                />
                <StatCard
                  icon={AlertCircle}
                  label="Needs review"
                  value={review}
                  note="Require attention"
                  color="amber"
                />
                <StatCard
                  icon={XCircle}
                  label="Failed"
                  value={failed}
                  note="Validation failures"
                  color="red"
                />
              </section>

              <section className="content-card">
                <div className="section-heading">
                  <div>
                    <h2>Recent invoices</h2>
                    <p>Your latest processed documents</p>
                  </div>
                  <button
                    className="text-button"
                    onClick={() => navigate('invoices')}
                  >
                    View all <ChevronRight size={15} />
                  </button>
                </div>

                <InvoiceTable
                  invoices={invoices.slice(0, 8)}
                  loading={loading}
                  onOpen={openInvoice}
                />
              </section>

              <div className="info-strip">
                <ShieldCheck size={21} />
                <div>
                  <strong>Financial validation stays deterministic</strong>
                  <p>
                    AI assists document extraction. Python validation rules
                    remain responsible for checking invoice calculations.
                  </p>
                </div>
              </div>
            </>
          )}

          {page === 'invoices' && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">RECORDS</div>
                  <h1>All invoices</h1>
                  <p>Browse, review and export processed invoices.</p>
                </div>

                <button
                  className="primary-button"
                  onClick={() => navigate('upload')}
                >
                  <UploadCloud size={17} /> Upload invoice
                </button>
              </div>

              <section className="content-card">
                <div className="section-heading">
                  <div>
                    <h2>Invoice records</h2>
                    <p>{total} stored invoices</p>
                  </div>
                </div>

                <InvoiceTable
                  invoices={invoices}
                  loading={loading}
                  onOpen={openInvoice}
                />
              </section>
            </>
          )}

          {page === 'upload' && (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">DOCUMENT PROCESSING</div>
                  <h1>Upload invoice</h1>
                  <p>Submit a PDF for extraction and verification.</p>
                </div>
              </div>

              <section className="upload-card">
                <form onSubmit={uploadInvoice}>
                  <label className="drop-zone">
                    <input
                      type="file"
                      accept=".pdf,application/pdf"
                      onChange={event =>
                        setFile(event.target.files?.[0] || null)
                      }
                    />

                    <div className="upload-icon">
                      <UploadCloud size={30} />
                    </div>

                    <h2>
                      {file ? file.name : 'Choose an invoice PDF'}
                    </h2>

                    <p>
                      {file
                        ? `${(file.size / 1024 / 1024).toFixed(2)} MB selected`
                        : 'Drag and drop your file here, or click to browse'}
                    </p>

                    <span className="file-hint">
                      PDF format Â· Maximum file size 15 MB
                    </span>
                  </label>

                  <div className="upload-actions">
                    <span>
                      <ShieldCheck size={16} />
                      Files are processed through your local backend.
                    </span>

                    <button
                      className="primary-button"
                      type="submit"
                      disabled={!file || uploading}
                    >
                      {uploading ? (
                        <>
                          <LoaderCircle className="spin" size={17} />
                          Processing...
                        </>
                      ) : (
                        <>
                          <UploadCloud size={17} />
                          Process invoice
                        </>
                      )}
                    </button>
                  </div>
                </form>
              </section>

              <div className="processing-steps">
                <h3>Processing workflow</h3>

                <div className="step-row">
                  <span>01</span>
                  <div>
                    <strong>PDF extraction</strong>
                    <p>Extract digital text or use OCR for scanned pages.</p>
                  </div>
                </div>

                <div className="step-row">
                  <span>02</span>
                  <div>
                    <strong>Intelligent field extraction</strong>
                    <p>Identify vendor, buyer, invoice details and line items.</p>
                  </div>
                </div>

                <div className="step-row">
                  <span>03</span>
                  <div>
                    <strong>GST and financial validation</strong>
                    <p>Verify tax calculations, totals and consistency.</p>
                  </div>
                </div>

                <div className="step-row">
                  <span>04</span>
                  <div>
                    <strong>Secure record storage</strong>
                    <p>Save the processed invoice and validation result.</p>
                  </div>
                </div>
              </div>
            </>
          )}

          {page === 'review' && selected && (
            <>
              <div className="page-heading">
                <div>
                  <button
                    className="back-button"
                    onClick={() => navigate('invoices')}
                  >
                    <ArrowLeft size={15} /> Back to invoices
                  </button>

                  <div className="eyebrow">INVOICE DETAILS</div>

                  <h1>
                    {currentInvoice.invoice_number ||
                      selected.source_file ||
                      'Invoice review'}
                  </h1>

                  <p>
                    {selected.source_file || 'Processed invoice'} Â· {selected.id}
                  </p>
                </div>

                <button
                  className="secondary-button"
                  onClick={exportInvoice}
                >
                  <ArrowDownToLine size={17} /> Export JSON
                </button>
              </div>

              <div className="review-summary">
                <div>
                  <span>Vendor</span>
                  <strong>{currentInvoice.vendor || 'Not identified'}</strong>
                </div>

                <div>
                  <span>Invoice date</span>
                  <strong>{currentInvoice.invoice_date || 'â€”'}</strong>
                </div>

                <div>
                  <span>Grand total</span>
                  <strong>{money(currentInvoice.grand_total)}</strong>
                </div>

                <div>
                  <span>Validation</span>
                  <Status value={validationStatus} />
                </div>
              </div>

              <section className="content-card pdf-extraction-card">
                <div className="section-heading">
                  <div>
                    <h2>PDF processing details</h2>
                    <p>How each page was processed</p>
                  </div>
                  <FileText size={20} />
                </div>

                {selected.pdf_extraction ? (
                  <>
                    <div className="pdf-metrics">
                      <div>
                        <span>Total pages</span>
                        <strong>{selected.pdf_extraction.total_pages ?? 0}</strong>
                      </div>
                      <div>
                        <span>Digital pages</span>
                        <strong>{selected.pdf_extraction.digital_pages ?? 0}</strong>
                      </div>
                      <div>
                        <span>OCR pages</span>
                        <strong>{selected.pdf_extraction.ocr_pages ?? 0}</strong>
                      </div>
                      <div>
                        <span>Characters extracted</span>
                        <strong>{selected.pdf_extraction.total_characters ?? 0}</strong>
                      </div>
                    </div>

                    <div className="pdf-extraction-status">
                      <span>Extraction status</span>
                      <strong>
                        {(selected.pdf_extraction.status || 'unknown')
                          .replaceAll('_', ' ')}
                      </strong>
                    </div>

                    <div className="pdf-page-list">
                      <strong>Page-by-page processing</strong>

                      {(selected.pdf_extraction.page_details || []).map(
                        (page, index) => (
                          <div className="pdf-page-row" key={page.page ?? index}>
                            <span>Page {page.page ?? index + 1}</span>
                            <span>{page.characters ?? 0} characters</span>
                            <span className={
                              page.extraction_method === 'ocr'
                                ? 'pdf-method-ocr'
                                : 'pdf-method-digital'
                            }>
                              {page.extraction_method === 'ocr'
                                ? 'OCR'
                                : 'Digital text'}
                            </span>
                          </div>
                        )
                      )}
                    </div>
                  </>
                ) : (
                  <p className="empty-small">
                    PDF extraction details are not available for this record.
                  </p>
                )}
              </section>

              <div className="review-grid">
                <section className="content-card">
                  <div className="section-heading">
                    <div>
                      <h2>Extracted invoice data</h2>
                      <p>Review or correct the extracted fields</p>
                    </div>
                  </div>

                  <div className="editor-note">
                    Edit the JSON below and save to revalidate the invoice.
                  </div>

                  <textarea
                    className="json-editor"
                    value={editText}
                    onChange={event => setEditText(event.target.value)}
                    spellCheck="false"
                  />

                  <button
                    className="primary-button save-button"
                    onClick={saveCorrections}
                    disabled={saving}
                  >
                    {saving ? (
                      <>
                        <LoaderCircle className="spin" size={17} />
                        Saving...
                      </>
                    ) : (
                      <>
                        <CheckCircle2 size={17} />
                        Save and revalidate
                      </>
                    )}
                  </button>
                </section>

                <div className="review-side">
                  <section className="content-card validation-card">
                    <div className="section-heading">
                      <div>
                        <h2>Validation result</h2>
                        <p>Financial verification</p>
                      </div>
                      <Activity size={20} />
                    </div>

                    <Status value={validationStatus} />

                    {validation.message && (
                      <p className="validation-message">
                        {validation.message}
                      </p>
                    )}

                    {checks.length > 0 && (
                      <div className="check-list">
                        {checks.map((check, index) => (
                          <div
                            className="check-row"
                            key={`${check.check || 'check'}-${index}`}
                          >
                            <div>
                              <strong>
                                {String(
                                  check.check || 'Validation check'
                                ).replaceAll('_', ' ')}
                              </strong>
                              <p>{check.message || ''}</p>
                            </div>

                            <span
                              className={
                                check.passed
                                  ? 'check-passed'
                                  : 'check-failed'
                              }
                            >
                              {check.passed ? 'Passed' : 'Review'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    {validation.warnings?.length > 0 && (
                      <div className="validation-warnings">
                        <strong>Warnings</strong>
                        {validation.warnings.map((warning, index) => (
                          <p key={index}>{warning}</p>
                        ))}
                      </div>
                    )}

                    {validation.gst_reconciliation && (
                      <div className="gst-box">
                        <strong>GST reconciliation</strong>

                        <div>
                          <span>Product GST</span>
                          <b>
                            {money(
                              validation.gst_reconciliation.product_gst
                            )}
                          </b>
                        </div>

                        <div>
                          <span>Printed GST</span>
                          <b>
                            {money(
                              validation.gst_reconciliation.printed_invoice_gst
                            )}
                          </b>
                        </div>

                        <div>
                          <span>Difference</span>
                          <b>
                            {money(
                              validation.gst_reconciliation.unreconciled_difference
                            )}
                          </b>
                        </div>

                        <Status
                          value={validation.gst_reconciliation.status}
                        />
                      </div>
                    )}

                    {selected.ai_processing && (
                      <div className="ai-info">
                        <Activity size={15} />
                        AI extraction:{' '}
                        {selected.ai_processing.status || 'Not recorded'}
                      </div>
                    )}
                  </section>

                  <section className="content-card">
                    <div className="section-heading">
                      <div>
                        <h2>Revision history</h2>
                        <p>Previous saved versions</p>
                      </div>
                      <FileClock size={19} />
                    </div>

                    {revisions.length === 0 ? (
                      <p className="empty-small">
                        No previous revisions recorded.
                      </p>
                    ) : (
                      revisions.map((revision, index) => (
                        <div className="revision-item" key={index}>
                          <Clock3 size={16} />
                          <div>
                            <strong>
                              Revision {revisions.length - index}
                            </strong>
                            <small>
                              {revision.revision_saved_at
                                ? new Date(
                                    /Z$|[+-]\d{2}:\d{2}$/.test(revision.revision_saved_at)
                                      ? revision.revision_saved_at
                                      : `${revision.revision_saved_at}Z`
                                  ).toLocaleString('en-IN', {
                                    timeZone: 'Asia/Kolkata',
                                    day: 'numeric',
                                    month: 'numeric',
                                    year: 'numeric',
                                    hour: 'numeric',
                                    minute: '2-digit',
                                    second: '2-digit',
                                    hour12: true,
                                  })
                                : 'Previous version'}
                            </small>
                          </div>
                        </div>
                      ))
                    )}
                  </section>
                </div>
              </div>
            </>
          )}
        </div>
      </main>
    </div>
  )
}

function StatCard({ icon: Icon, label, value, note, color }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${color}`}>
        <Icon size={20} />
      </div>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      <div className="stat-note">{note}</div>
    </div>
  )
}

function InvoiceTable({ invoices, loading, onOpen }) {
  if (loading) {
    return (
      <div className="empty-state">
        <LoaderCircle className="spin" size={23} />
        Loading invoices...
      </div>
    )
  }

  if (!invoices.length) {
    return (
      <div className="empty-state">
        <FileText size={28} />
        <strong>No invoices yet</strong>
        <span>Upload a PDF to get started.</span>
      </div>
    )
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>INVOICE</th>
            <th>VENDOR</th>
            <th>DATE</th>
            <th>AMOUNT</th>
            <th>STATUS</th>
            <th />
          </tr>
        </thead>

        <tbody>
          {invoices.map((item, index) => {
            const invoice = item.invoice || {}

            return (
              <tr
                key={item.id || index}
                onClick={() => onOpen(item.id)}
              >
                <td>
                  <strong>
                    {invoice.invoice_number || item.source_file || 'â€”'}
                  </strong>
                  <small>{item.source_file || ''}</small>
                </td>

                <td>{invoice.vendor || 'â€”'}</td>
                <td>{invoice.invoice_date || 'â€”'}</td>
                <td className="amount-cell">
                  {money(invoice.grand_total)}
                </td>


                <td>
                  <div className="invoice-status-group">
                    <Status
                      value={
                        item.validation?.validation_status ||
                        item.validation?.status
                      }
                    />

                    {item.possible_duplicate && (
                      <>
                        <span className="duplicate-warning">
                          <AlertCircle size={14} />
                          Possible duplicate
                        </span>

                        <div className="duplicate-match-list">
                          <small>Other matching records:</small>

                          {(item.matching_records || []).map((match) => (
                            <button
                              key={match.id}
                              type="button"
                              className="duplicate-match-link"
                              title={`Open ${match.source_file || 'matching invoice'}`}
                              onClick={(event) => {
                                event.stopPropagation()
                                onOpen(match.id)
                              }}
                            >
                              {match.source_file || match.id}
                            </button>
                          ))}
                        </div>
                      </>
                    )}
                  </div>
                </td>


                <td>
                  <ChevronRight size={17} className="row-chevron" />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default App
