import { api, money, showToast, telegram } from "./core.js?v=20261225-1";
import { bindForm, requestConfirmation } from "./ui.js?v=20261225-1";
import { load } from "./dashboard.js?v=20261225-1";
import { createRequestGuard } from "./request-guard.js?v=20261225-1";
import { revealBudgetSection } from "./home-navigation.js?v=20261225-1";

function fillSelect(id, options) {
  const select = document.getElementById(id);
  const previous = select.value;
  select.replaceChildren(...options.map(([value, label]) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    return option;
  }));
  if (options.some(([value]) => String(value) === previous)) select.value = previous;
  else if (id === "wallet-destination") select.value = "savings";
}

export function initWallets() {
  let refunds = [];
  function setRefundAmount() {
    const row = refunds.find((item) => String(item.id) === document.getElementById("wallet-original").value);
    const amount = document.getElementById("wallet-refund-amount");
    amount.value = row?.refundable || "";
    amount.max = row?.refundable || "0";
    document.querySelector("#wallet-refund-form button").disabled = !row;
  }
  document.addEventListener("cash:dashboard", ({ detail }) => {
    const options = [["main", `Основной · ${money(detail.state.available)}`], ["savings", `Накопления · ${money(detail.state.savings)}`], ...detail.accounts.map((row) => [`account:${row.id}`, `${row.name} · ${money(row.balance)}`])];
    for (const id of ["expense-wallet", "wallet-source", "wallet-destination"]) fillSelect(id, options);
    fillSelect("save-destination", options.filter(([value]) => value !== "main"));
    refunds = detail.refundable_expenses || [];
    fillSelect("wallet-original", refunds.map((row) => [row.id, `#${row.id} · ${row.description} · ${row.created_at.slice(0, 10)} · ${money(row.refundable)}`]));
    setRefundAmount();
  });
  document.getElementById("wallet-original").addEventListener("change", setRefundAmount);
  document.getElementById("history").addEventListener("click", (event) => {
    const button = event.target.closest("[data-wallet-refund]");
    if (!button) return;
    const row = refunds.find((item) => String(item.id) === button.dataset.walletRefund);
    if (!row) { showToast("Эта покупка уже возвращена полностью"); return; }
    document.querySelector('[data-tab-target="budget"]').click();
    document.getElementById("wallet-original").value = String(row.id);
    setRefundAmount();
    revealBudgetSection("wallet-refund-panel");
    document.getElementById("wallet-refund-amount").focus({ preventScroll: true });
  });
  for (const [form, kind] of [["wallet-transfer-form", "transfer"], ["wallet-refund-form", "refund"]]) {
    const requestGuard=createRequestGuard(kind,telegram);
    bindForm(form, async () => {
      const body = kind === "transfer" ? {
        source: document.getElementById("wallet-source").value,
        destination: document.getElementById("wallet-destination").value,
        amount: Number(document.getElementById("wallet-transfer-amount").value),
      } : {
        original_id: Number(document.getElementById("wallet-original").value),
        amount: Number(document.getElementById("wallet-refund-amount").value),
      };
      if(!Number.isFinite(body.amount)||body.amount<=0){showToast("Введите положительную сумму");return;}
      if (!await requestConfirmation(`${kind === "transfer" ? "Перевести" : "Вернуть на исходный счёт"} ${money(body.amount)}?`)) return;
      const signature = JSON.stringify(body);
      const ticket=await requestGuard.claim(signature);
      await api(`/api/wallets/${kind}`, { method: "POST", body: JSON.stringify({ ...body, request_id: ticket.id }) });
      requestGuard.finish(ticket);
      document.getElementById(kind === "transfer" ? "wallet-transfer-amount" : "wallet-refund-amount").value = "";
      const success = kind === "transfer" ? "Перевод выполнен." : "Возврат учтён.";
      try { await load(); showToast(success); }
      catch (_) { showToast(success+" Экран не обновился; нажмите «Обновить»."); }
    });
  }
}
