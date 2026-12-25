import { renderAccounts } from "./accounts.js?v=20261225-3";
import { renderState } from "./budget.js?v=20261225-3";
import { api, money } from "./core.js?v=20261225-3";
import { renderHistory, renderCategories, renderRecentHome } from "./history.js?v=20261225-3";
import { renderExpenseCharts } from "./expense-charts.js?v=20261225-3";
import { renderRadar } from "./radar.js?v=20261225-3";
import { renderRecurring, renderUpcomingPayment } from "./recurring.js?v=20261225-3";
import { renderSources, renderSourcesOverview } from "./sources.js?v=20261225-3";
import { store } from "./store.js?v=20261225-3";
import { renderPlans } from "./plans-view.js?v=20261225-3";
import { renderLimits } from "./limits-view.js?v=20261225-3";
import { renderWeekly } from "./weekly-view.js?v=20261225-3";
import { renderUndo } from "./undo-actions.js?v=20261225-3";
import { refreshCalculators } from "./calculators.js?v=20261225-3";
import { refreshIcons } from "./ui.js?v=20261225-3";
import { renderPayments } from "./payments.js?v=20261225-3";
import { renderCalendar } from "./calendar.js?v=20261225-3";

let loadSequence = 0;

async function load() {
  const sequence = ++loadSequence;
  const sync=document.getElementById("sync-state");
  if(sync){sync.dataset.state="loading";sync.textContent="Обновляется…";}
  let dashboard;
  try {dashboard=await api("/api/dashboard");}
  catch(error){if(sequence===loadSequence&&sync){sync.dataset.state="stale";sync.textContent=sync.dataset.last ? "Нет связи · данные на "+sync.dataset.last : "Нет связи · баланс не загружен";}throw error;}
  if (sequence !== loadSequence) return;
  store.dashboard = dashboard;
  const { state, analytics, recurring, accounts } = dashboard;
  const history = [...dashboard.transactions, ...dashboard.planning.undo_history];
  // Ledger rows use insertion order, not ambiguous historical local clocks.
  const select=document.getElementById("history-filter");
  if(select){const previous=select.value;select.replaceChildren(...[["","Все счета"],["main","Основной"],["savings","Накопления"],...accounts.map(a=>["account:"+a.id,a.name])].map(([value,label])=>{const o=document.createElement("option");o.value=value;o.textContent=label;return o;}));select.value=previous;}
  const ledger=dashboard.ledger||{};
  const salary=document.getElementById("salary-card"),last=ledger.last_income;
  salary.hidden=!(ledger.verified&&last);
  if(!salary.hidden){
    document.getElementById("salary-date").textContent=last.date.split("-").reverse().join(".");
    document.getElementById("salary-source").textContent=last.label;
    for(const k of ["before","gross","fee","net","after"])document.getElementById("salary-"+k).textContent=money(k==="fee"?last.withheld:last[k]);
  }
  document.getElementById("net-transfers").textContent=ledger.verified?money(Number(ledger.transfers)+Number(ledger.saved)):"—";
  const sources = dashboard.income_sources;
  renderState(state);
  renderRadar(dashboard.radar);
  renderHistory(history);
  renderRecentHome(dashboard.transactions);
  renderCategories(analytics.categories);
  renderExpenseCharts(analytics);
  renderRecurring(recurring);
  renderUpcomingPayment(recurring);
  renderSources(sources);
  renderSourcesOverview(sources);
  renderAccounts(accounts, state);
  renderPayments(dashboard.payments);
  document.getElementById("forecast-confirmed").textContent = money(dashboard.radar.projected_balance);
  renderPlans(dashboard.planning, sources);
  const expectedEvents = dashboard.planning.plans.filter((plan) => plan.source_available && plan.due_date >= state.period_start && plan.due_date <= state.period_end).map((plan) => ({ date: plan.due_date, title: plan.title, amount: plan.net, kind: "planned_income" }));
  renderCalendar([...dashboard.radar.calendar, ...expectedEvents].sort((a, b) => a.date.localeCompare(b.date)));
  renderLimits(dashboard.planning, state);
  renderWeekly(dashboard.planning.weekly);
  renderUndo(dashboard.planning.undo);
  refreshCalculators();
  refreshIcons();
  document.dispatchEvent(new CustomEvent("cash:dashboard", { detail: dashboard }));
  if(sync){sync.dataset.state="fresh";sync.dataset.last=new Intl.DateTimeFormat("ru-RU",{hour:"2-digit",minute:"2-digit",timeZone:"Europe/Moscow"}).format(new Date());sync.textContent="Обновлено "+sync.dataset.last+" МСК";}
}

export { load };
