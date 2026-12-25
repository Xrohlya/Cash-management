import { renderState } from "./budget.js?v=20261225-2";
import { telegram, operationLabels, operation, api, showToast } from "./core.js?v=20261225-2";
import { load } from "./dashboard.js?v=20261225-2";
import { createRequestGuard } from "./request-guard.js?v=20261225-2";

function initOperationsActions() {
  const requestGuard=createRequestGuard("operation",telegram);

  function updateIncomePreview() {
    const select = document.getElementById("income-source");
    const selected = select?.selectedOptions?.[0];
    const amount = Number(document.getElementById("amount").value);
    const percent = Number(selected?.dataset?.percent || 0);
    const withheld = Math.round(amount * percent) / 100;
    document.getElementById("income-preview").textContent = amount > 0 ? `К зачислению: ${(amount-withheld).toLocaleString("ru-RU",{maximumFractionDigits:2})} ₽ · удержание ${withheld.toLocaleString("ru-RU")} ₽` : "";
  }
  document.getElementById("amount").addEventListener("input",updateIncomePreview);
  document.getElementById("income-source").addEventListener("change",updateIncomePreview);
  document.addEventListener?.("cash:dashboard",({detail})=>{
    const select=document.getElementById("income-source"), previous=select.value;
    const first=document.createElement("option"); first.value=""; first.textContent="Без источника · 0%";
    select.replaceChildren(first,...detail.income_sources.filter(x=>Number(x.active)).map(x=>{
      const o=document.createElement("option");o.value=String(x.id);o.textContent=`${x.name} · ${x.withholding_percent}%`;o.dataset.name=x.name;o.dataset.percent=String(x.withholding_percent);return o;
    }));
    if([...select.options].some(o=>o.value===previous))select.value=previous;
    updateIncomePreview();
  });
  function updateControls() {
    const saving = operation.kind === "save";
    document.getElementById("expense-wallet-control").hidden = !["expense","rent"].includes(operation.kind);
    document.getElementById("quick-expenses").hidden = operation.kind !== "expense";
    document.getElementById("operation-receipt-control").hidden = saving;
    document.getElementById("operation-description-control").hidden = saving;
    document.getElementById("description").disabled = saving;
    document.getElementById("save-destination-control").hidden = !saving;
    document.getElementById("save-destination").disabled = !saving;
    document.getElementById("income-source-control").hidden = operation.kind !== "income";
    document.getElementById("income-source").disabled = operation.kind !== "income";
  }
  updateControls();
  document.querySelectorAll("[data-quick-expense]").forEach((button) => {
    button.addEventListener("click", () => {
      operation.kind = "expense";
      updateControls();
      document.querySelectorAll("#operation-kind button").forEach((item) => item.classList.toggle("active", item.dataset.kind === "expense"));
      document.getElementById("description").value = button.dataset.quickExpense;
      document.getElementById("submit").textContent = operationLabels.expense[0];
      document.getElementById("amount").focus();
      telegram?.HapticFeedback?.selectionChanged?.();
    });
  });

  document.getElementById("operation-kind").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-kind]");
    if (!button) return;
    operation.kind = button.dataset.kind;
    updateControls();
    document.querySelectorAll("#operation-kind button").forEach((item) => item.classList.toggle("active", item === button));
    document.getElementById("submit").textContent = operationLabels[operation.kind][0];
    document.getElementById("description").placeholder = operationLabels[operation.kind][1];
  });

  document.getElementById("operation-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = document.getElementById("submit");
    if (submit.disabled) return;
    submit.disabled = true;
    try {
      const payload = {
        amount: Number(document.getElementById("amount").value),
        description: document.getElementById("description").value.trim(),
      };
      if (!Number.isFinite(payload.amount) || payload.amount <= 0 || payload.amount > 1000000000) {showToast("Введите положительную сумму");return;}
      if(operation.kind === "income") {
        const select=document.getElementById("income-source"), option=select.selectedOptions?.[0];
        if(select.value && option) {
          payload.source_id=Number(select.value);
          payload.expected_source_name=option.dataset.name;
          payload.expected_withholding_percent=Number(option.dataset.percent);
        }
      }
      if (operation.kind === "expense") payload.wallet = document.getElementById("expense-wallet").value;
      let endpoint = operation.kind === "expense" ? "/api/wallets/expense" : `/api/${operation.kind}`;
      if(operation.kind==="rent"){
        payload.description="Квартира";
        const selected=document.getElementById("expense-wallet").value;
        if(selected && selected!=="main"){endpoint="/api/wallets/expense";payload.wallet=selected;}
      }
      if (operation.kind === "save") {
        const destination = document.getElementById("save-destination").value;
        payload.description = "Накопления";
        if (destination !== "savings") {
          endpoint = "/api/wallets/transfer";
          delete payload.description;
          payload.source = "main";
          payload.destination = destination;
        }
      }
      const signature = JSON.stringify([operation.kind, payload]);
      const ticket=await requestGuard.claim(signature);
      payload.request_id=ticket.id;
      const state = await api(endpoint, { method: "POST", body: JSON.stringify(payload) });
      // The write has committed. Clear the input before a separate read can fail.
      requestGuard.finish(ticket);
      event.target.reset();
      document.getElementById("amount").value = "";
      document.getElementById("description").value = "";
      telegram?.HapticFeedback?.notificationOccurred("success");
      try {
        renderState(state);
        await load();
        showToast("Операция сохранена");
      } catch (_) {
        showToast("Операция сохранена. Не удалось обновить экран; нажмите «Обновить».");
      }
      updateIncomePreview();
    } catch (error) {
      telegram?.HapticFeedback?.notificationOccurred("error");
      showToast("Не подтверждено: "+error.message+". Проверьте историю перед новой записью.");
    } finally {
      submit.disabled = false;
    }
  });
}

export { initOperationsActions };
