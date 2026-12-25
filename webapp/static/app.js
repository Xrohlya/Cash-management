import { telegram, initData, selectTab, showToast } from "./modules/core.js?v=20261225-2";
import { load } from "./modules/dashboard.js?v=20261225-2";
import { initSourcesActions } from "./modules/sources-actions.js?v=20261225-2";
import { initAccountsActions } from "./modules/accounts-actions.js?v=20261225-2";
import { initHistoryActions } from "./modules/history-actions.js?v=20261225-2";
import { initResetActions } from "./modules/reset-actions.js?v=20261225-2";
import { initOperationsActions } from "./modules/operations-actions.js?v=20261225-2";
import { initReceiptActions } from "./modules/receipt-actions.js?v=20261225-2";
import { initNavigationActions } from "./modules/navigation-actions.js?v=20261225-2";
import { initSettingsActions } from "./modules/settings-actions.js?v=20261225-2";
import { initRecurringActions } from "./modules/recurring-actions.js?v=20261225-2";
import { initPlansActions } from "./modules/plans-actions.js?v=20261225-2";
import { initLimitsActions } from "./modules/limits-actions.js?v=20261225-2";
import { initUndoActions } from "./modules/undo-actions.js?v=20261225-2";
import { initCalculators } from "./modules/calculators.js?v=20261225-2";
import { refreshIcons } from "./modules/ui.js?v=20261225-2";
import { initPetWorld } from "./pets/app.js?v=20261225-2";
import { initWallets } from "./modules/wallets.js?v=20261225-2";
import { initHomeNavigation, revealBudgetSection } from "./modules/home-navigation.js?v=20261225-2";

initSourcesActions();
initAccountsActions();
initHistoryActions();
initResetActions();
initOperationsActions();
initReceiptActions();
initNavigationActions();
initSettingsActions();
initRecurringActions();
initPlansActions();
initLimitsActions();
initUndoActions();
initCalculators();
initPetWorld();
initWallets();
initHomeNavigation();
refreshIcons();
window.addEventListener("load", refreshIcons);

if (!initData) {
  document.getElementById("blocking-message").hidden = false;
} else {
  telegram?.ready(); telegram?.expand();
  try { telegram?.setHeaderColor?.("#101722"); telegram?.setBackgroundColor?.("#080b10"); telegram?.setBottomBarColor?.("#101722"); } catch(_){}
  const safeArea=()=>{
    const inset=telegram?.contentSafeAreaInset;
    if(inset) for(const edge of ["top","bottom","left","right"])document.documentElement.style.setProperty("--tg-content-"+edge,Number(inset[edge]||0)+"px");
  };
  safeArea(); telegram?.onEvent?.("contentSafeAreaChanged",safeArea);
  const back=()=>{selectTab("budget");window.scrollTo({top:0});};
  telegram?.BackButton?.onClick?.(back);
  document.addEventListener("cash:tab",e=>{try{if(e.detail==="budget")telegram?.BackButton?.hide?.();else telegram?.BackButton?.show?.();}catch(_){}});
  const action=new URLSearchParams(location.search).get("action");
  selectTab(action?"budget":sessionStorage.getItem("cash-management-tab")||"budget",false);
  load().then(()=>{
    if(["expense","income"].includes(action)) {document.querySelector(`#operation-kind [data-kind="${action}"]`)?.click();revealBudgetSection("operation-section");}
    if(action==="transfer")revealBudgetSection("wallet-transfer-panel");
  }).catch(error=>showToast(error.message));
  window.addEventListener("online",()=>load().catch(()=>{}));
  window.addEventListener("offline",()=>{const s=document.getElementById("sync-state");s.dataset.state="stale";s.textContent="Нет связи"+(s.dataset.last?" · данные на "+s.dataset.last:"");});
}
