// --- Generic modal handling ---

function openModal(id) {
  const overlay = document.getElementById("modal-overlay");
  if (!overlay) return;
  document.querySelectorAll(".modal-panel").forEach((m) => m.classList.add("hidden"));
  overlay.classList.remove("hidden");
  const panel = document.getElementById(id);
  if (panel) panel.classList.remove("hidden");
}

function closeModals() {
  const overlay = document.getElementById("modal-overlay");
  if (!overlay) return;
  overlay.classList.add("hidden");
  document.querySelectorAll(".modal-panel").forEach((m) => m.classList.add("hidden"));
}

document.addEventListener("click", (e) => {
  const opener = e.target.closest("[data-open-modal]");
  if (opener) {
    const modalId = opener.getAttribute("data-open-modal");

    if (modalId === "modal-edit-product") populateEditForm(opener, "form-edit-product", "/products/", "/edit");
    if (modalId === "modal-edit-supplier") populateEditForm(opener, "form-edit-supplier", "/suppliers/", "/edit");
    if (modalId === "modal-edit-customer") populateEditForm(opener, "form-edit-customer", "/customers/", "/edit");
    if (modalId === "modal-stock") populateStockForm(opener);
    if (modalId === "modal-edit-account") populateEditAccountForm(opener);
    if (modalId === "modal-pay-bill") populatePayBillForm(opener);
    if (modalId === "modal-pay-invoice") populatePayInvoiceForm(opener);

    openModal(modalId);
    return;
  }
  if (e.target.classList.contains("modal-close") || e.target.id === "modal-overlay") {
    closeModals();
  }
});

function populateEditForm(opener, formId, pathPrefix, pathSuffix) {
  const form = document.getElementById(formId);
  if (!form) return;
  const id = opener.getAttribute("data-edit-id");
  form.action = pathPrefix + id + pathSuffix;
  for (const attr of opener.attributes) {
    if (!attr.name.startsWith("data-edit-") || attr.name === "data-edit-id") continue;
    const field = attr.name.replace("data-edit-", "");
    const input = form.querySelector(`[name="${field}"]`);
    if (input) input.value = attr.value;
  }
  // Product edit form doesn't accept SKU changes or opening stock — hide those inputs.
  if (formId === "form-edit-product") {
    form.querySelectorAll(".sku-input, .opening-stock-field").forEach((el) => {
      const wrapper = el.closest("div");
      if (wrapper) wrapper.classList.add("hidden");
    });
  }
}

function populateStockForm(opener) {
  const form = document.getElementById("form-stock");
  const nameEl = document.getElementById("stock-product-name");
  if (!form) return;
  const id = opener.getAttribute("data-stock-product-id");
  const name = opener.getAttribute("data-stock-product-name");
  form.action = `/products/${id}/adjust-stock`;
  if (nameEl) nameEl.textContent = name;
}

function populateEditAccountForm(opener) {
  const form = document.getElementById("form-edit-account");
  if (!form) return;
  const id = opener.getAttribute("data-edit-id");
  const isSystem = opener.getAttribute("data-edit-is-system") === "1";
  form.action = `/finance/accounts/${id}/edit`;
  form.querySelector('[name="name"]').value = opener.getAttribute("data-edit-name");
  const typeSelect = form.querySelector('[name="account_type"]');
  if (typeSelect) typeSelect.value = opener.getAttribute("data-edit-account_type");
  const activeCheckbox = form.querySelector('[name="is_active"]');
  if (activeCheckbox) activeCheckbox.checked = opener.getAttribute("data-edit-is_active") === "1";
  form.querySelectorAll(".account-edit-non-system").forEach((el) => {
    el.classList.toggle("hidden", isSystem);
  });
}

function populatePayBillForm(opener) {
  const form = document.getElementById("form-pay-bill");
  if (!form) return;
  document.getElementById("pay-bill-hidden-id").value = opener.getAttribute("data-pay-bill-id");
  document.getElementById("pay-bill-hidden-supplier").value = opener.getAttribute("data-pay-supplier-id");
  document.getElementById("pay-bill-amount").value = opener.getAttribute("data-pay-balance");
  document.getElementById("pay-bill-supplier").textContent = opener.getAttribute("data-pay-supplier-name");
  document.getElementById("pay-bill-number").textContent = opener.getAttribute("data-pay-bill-number");
}

function populatePayInvoiceForm(opener) {
  const form = document.getElementById("form-pay-invoice");
  if (!form) return;
  document.getElementById("pay-invoice-hidden-id").value = opener.getAttribute("data-pay-invoice-id");
  document.getElementById("pay-invoice-hidden-customer").value = opener.getAttribute("data-pay-customer-id");
  document.getElementById("pay-invoice-amount").value = opener.getAttribute("data-pay-balance");
  document.getElementById("pay-invoice-customer").textContent = opener.getAttribute("data-pay-customer-name");
  document.getElementById("pay-invoice-number").textContent = opener.getAttribute("data-pay-invoice-number");
}

// --- Purchase order: dynamic line items ---

function initLineItemBuilder(opts) {
  const addBtn = document.getElementById(opts.addBtnId);
  const body = document.getElementById(opts.bodyId);
  const template = document.getElementById(opts.templateId);
  if (!addBtn || !body || !template) return;

  function addRow() {
    const fragment = template.content.cloneNode(true);
    body.appendChild(fragment);
    const row = body.lastElementChild;
    wireRow(row);
    return row;
  }

  function wireRow(row) {
    const removeBtn = row.querySelector(".remove-line-item");
    removeBtn.addEventListener("click", () => {
      row.remove();
      opts.recalc();
    });
    row.querySelectorAll("select, input").forEach((el) => {
      el.addEventListener("input", () => {
        opts.onRowChange(row);
        opts.recalc();
      });
      el.addEventListener("change", () => {
        opts.onRowChange(row);
        opts.recalc();
      });
    });
  }

  addBtn.addEventListener("click", () => {
    addRow();
    opts.recalc();
  });

  addRow();
  opts.recalc();
}

function formatMoney(n) {
  return n.toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 0 });
}

// --- Purchase order form ---

document.addEventListener("DOMContentLoaded", () => {
  if (document.getElementById("po-line-template")) {
    initLineItemBuilder({
      addBtnId: "add-line-item",
      bodyId: "line-items-body",
      templateId: "po-line-template",
      onRowChange: (row) => {
        const select = row.querySelector(".po-product-select");
        const costInput = row.querySelector(".po-cost");
        const option = select.selectedOptions[0];
        if (option && option.dataset.cost && !costInput.dataset.touched) {
          costInput.value = option.dataset.cost;
        }
        if (document.activeElement === costInput) costInput.dataset.touched = "1";

        const qty = parseFloat(row.querySelector(".po-qty").value) || 0;
        const cost = parseFloat(costInput.value) || 0;
        row.querySelector(".po-line-total").textContent = formatMoney(qty * cost);
      },
      recalc: () => {
        let total = 0;
        document.querySelectorAll("#line-items-body .line-item-row").forEach((row) => {
          const qty = parseFloat(row.querySelector(".po-qty").value) || 0;
          const cost = parseFloat(row.querySelector(".po-cost").value) || 0;
          total += qty * cost;
        });
        const el = document.getElementById("po-grand-total");
        if (el) el.textContent = formatMoney(total);
      },
    });
  }

  // --- Sales order form ---

  if (document.getElementById("so-line-template")) {
    const businessState = (window.BUSINESS_STATE || "").trim().toLowerCase();

    const recalcSalesOrder = () => {
      let subtotal = 0;
      let discountTotal = 0;
      let taxable = 0;
      let gstTotal = 0;

      document.querySelectorAll("#line-items-body .line-item-row").forEach((row) => {
        const qty = parseFloat(row.querySelector(".so-qty").value) || 0;
        const price = parseFloat(row.querySelector(".so-price").value) || 0;
        const discount = parseFloat(row.querySelector(".so-discount").value) || 0;
        const gstRate = parseFloat(row.dataset.gst || "18");

        const gross = qty * price;
        const disc = gross * (discount / 100);
        const lineTaxable = gross - disc;
        const gst = lineTaxable * (gstRate / 100);

        subtotal += gross;
        discountTotal += disc;
        taxable += lineTaxable;
        gstTotal += gst;
      });

      const customerSelect = document.getElementById("customer-select");
      const customerOption = customerSelect ? customerSelect.selectedOptions[0] : null;
      const customerState = (customerOption && customerOption.dataset.state || "").trim().toLowerCase();
      const isInterstate = customerState !== "" && customerState !== businessState;

      document.getElementById("so-subtotal").textContent = "₹" + formatMoney(subtotal);
      document.getElementById("so-discount").textContent = "₹" + formatMoney(discountTotal);
      document.getElementById("so-taxable").textContent = "₹" + formatMoney(taxable);

      const gstRowsEl = document.getElementById("so-gst-rows");
      if (isInterstate) {
        gstRowsEl.innerHTML = `<div class="flex justify-between"><span>IGST</span><span>₹${formatMoney(gstTotal)}</span></div>`;
      } else {
        const half = gstTotal / 2;
        gstRowsEl.innerHTML = `
          <div class="flex justify-between"><span>CGST</span><span>₹${formatMoney(half)}</span></div>
          <div class="flex justify-between"><span>SGST</span><span>₹${formatMoney(half)}</span></div>`;
      }

      document.getElementById("so-total").textContent = "₹" + formatMoney(taxable + gstTotal);
    };

    initLineItemBuilder({
      addBtnId: "add-line-item",
      bodyId: "line-items-body",
      templateId: "so-line-template",
      onRowChange: (row) => {
        const select = row.querySelector(".so-product-select");
        const priceInput = row.querySelector(".so-price");
        const option = select.selectedOptions[0];
        if (option && option.dataset.price) {
          priceInput.value = option.dataset.price;
          row.dataset.gst = option.dataset.gst || "18";
        }
        const qty = parseFloat(row.querySelector(".so-qty").value) || 0;
        const price = parseFloat(priceInput.value) || 0;
        const discount = parseFloat(row.querySelector(".so-discount").value) || 0;
        const lineTaxable = qty * price * (1 - discount / 100);
        row.querySelector(".so-line-total").textContent = formatMoney(lineTaxable);
      },
      recalc: recalcSalesOrder,
    });

    const customerSelect = document.getElementById("customer-select");
    if (customerSelect) {
      customerSelect.addEventListener("change", recalcSalesOrder);
    }
  }

  // --- Journal entry form: dynamic debit/credit line builder ---

  if (document.getElementById("je-line-template")) {
    initLineItemBuilder({
      addBtnId: "add-line-item",
      bodyId: "line-items-body",
      templateId: "je-line-template",
      onRowChange: () => {},
      recalc: () => {
        let totalDebit = 0;
        let totalCredit = 0;
        document.querySelectorAll("#line-items-body .line-item-row").forEach((row) => {
          totalDebit += parseFloat(row.querySelector(".je-debit").value) || 0;
          totalCredit += parseFloat(row.querySelector(".je-credit").value) || 0;
        });
        document.getElementById("je-total-debit").textContent = formatMoney(totalDebit);
        document.getElementById("je-total-credit").textContent = formatMoney(totalCredit);
        const indicator = document.getElementById("je-balance-indicator");
        const balanced = totalDebit > 0 && Math.abs(totalDebit - totalCredit) < 0.005;
        indicator.textContent = balanced ? "Balanced" : "Unbalanced";
        indicator.className = balanced ? "text-emerald-600" : "text-red-600";
      },
    });
  }
});
