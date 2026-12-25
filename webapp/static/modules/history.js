import { kindLabels, money, shortDate, operationWord } from "./core.js?v=20261225-3";

let fullHistory=[];
function filterHistory(items, account) {
  if(!account)return items;
  return items.filter(r=>{
    if(r.kind==="cancelled")return false;
    if(r.wallet===account || r.destination===account)return true;
    if(account==="main")return !r.wallet && ["income","mandatory","expense","recurring","rent","save","account_transfer","account_return"].includes(r.kind);
    if(account==="savings")return r.kind==="save";
    return false;
  });
}
function renderHistory(items) {
  fullHistory=items;
  const select=document.getElementById("history-filter");
  if(select && !select.dataset.bound){
    select.dataset.bound="1";select.addEventListener("change",()=>renderHistory(fullHistory));
  }
  items=filterHistory(items,select?.value||"");
  const root = document.getElementById("history");
  if (!items.length) {
    root.innerHTML = '<p class="empty">Операций пока нет</p>';
    return;
  }
  root.replaceChildren(...items.map((item) => {
    const row = document.createElement("article");
    row.className = item.kind === "cancelled" ? "history-item cancelled" : "history-item";
    const title = document.createElement("strong");
    title.textContent = item.description || kindLabels[item.kind] || item.kind;
    const amount = document.createElement("b");
    const positive = item.kind === "income" || Number(item.amount) < 0;
    const transfer = item.wallet_operation === "transfer" || ["save","account_transfer", "account_return", "wallet_transfer"].includes(item.kind);
    amount.className = transfer ? "" : positive ? "positive" : "negative";
    amount.textContent = `${item.kind === "cancelled" ? "" : transfer ? "↔ " : positive ? "+" : "−"}${money(Math.abs(item.amount))}`;
    const meta = document.createElement("time");
    const label = item.wallet_operation === "refund" ? "Возврат покупки" : item.wallet_operation === "transfer" ? "Перевод" : item.kind === "wallet_expense" ? "Расход с другого счёта" : kindLabels[item.kind] || item.kind;
    meta.textContent = `${label} · ${shortDate(item.created_at)}`;
    row.append(title, amount, meta);
    if(item.main_balance_after != null && item.kind!=="cancelled" && !["wallet_expense","wallet_transfer"].includes(item.kind)){
      const balance=document.createElement("small");balance.className="history-balance";balance.textContent=`Основной после: ${money(item.main_balance_after)}`;row.append(balance);
    }
    for(const entry of item.wallet_balances_after||[]){
      const b=document.createElement("small"); b.className="history-balance";b.textContent=`${entry.name} после: ${money(entry.balance)}`;row.append(b);
    }
    if (["expense", "wallet_expense"].includes(item.kind) && item.amount > 0) {
      const refund = document.createElement("button");
      refund.type = "button";
      refund.className = "history-edit";
      refund.textContent = "Возврат";
      refund.dataset.walletRefund = item.id;
      row.append(refund);
    }
    if (item.kind === "expense" && item.amount > 0 && (!item.wallet_operation || item.wallet_operation === "expense" && item.wallet === "main")) {
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "history-edit";
      edit.textContent = "Изменить";
      edit.dataset.expenseEdit = item.id;
      edit.dataset.expenseAmount = item.amount;
      edit.dataset.expenseDescription = item.description;
      row.append(edit);
    }
    return row;
  }));
}

function renderCategories(items) {
  const root = document.getElementById("categories");
  if (!items.length) {
    root.innerHTML = '<p class="empty">Расходов в этом периоде пока нет</p>';
    return;
  }
  const maxAmount = Math.max(...items.map((item) => Number(item.amount || 0)), 1);
  root.replaceChildren(...items.map((item) => {
    const row = document.createElement("article");
    row.className = "category-item";
    const title = document.createElement("strong");
    title.textContent = item.name;
    const amount = document.createElement("b");
    amount.textContent = money(item.amount);
    const count = document.createElement("small");
    count.textContent = `${item.count} ${operationWord(item.count)}`;
    const bar = document.createElement("span");
    bar.className = "category-bar";
    bar.style.width = `${Math.max(4, Number(item.amount || 0) / maxAmount * 100)}%`;
    row.append(title, amount, count, bar);
    return row;
  }));
}

function renderRecentHome(items){
 const root=document.getElementById("recent-home");
 if(!root)return;
 root.replaceChildren(...items.filter(x=>x.kind!=="cancelled").slice(0,3).map(r=>{
  const row=document.createElement("article");row.className="recent-row";
  const label=document.createElement("span");label.textContent=r.description;
  const amount=document.createElement("b");const pos=r.kind==="income"||Number(r.amount)<0;const transfer=r.wallet_operation==="transfer"||["save","account_transfer","account_return","wallet_transfer"].includes(r.kind);
  amount.textContent=(transfer?"↔ ":pos?"+":"−")+money(Math.abs(Number(r.amount)));amount.className=transfer?"":pos?"positive":"negative";
  row.append(label,amount);return row;
 }));
 if(!root.children.length)root.textContent="Пока нет операций";
}
export { renderHistory, renderCategories, renderRecentHome };
