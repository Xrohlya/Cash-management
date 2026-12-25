import { money } from "./core.js?v=20261225-3";
const dateText=v=>v?v.split("-").reverse().slice(0,2).join("."):"—";
export function renderPayments(data){
 const root=document.getElementById("payments-overview");if(!root)return;
 root.replaceChildren();
 if(!data){root.textContent="Сводка пока недоступна";return;}
 const row=(title,amount,note,state)=>{
  const e=document.createElement("article");e.className="payment-row";
  const label=document.createElement("div"),name=document.createElement("strong"),small=document.createElement("small"),value=document.createElement("b");
  name.textContent=title;small.textContent=note;value.textContent=amount==null?"—":money(amount);value.dataset.state=state;
  label.append(name,small);e.append(label,value);root.append(e);
 };
 const paid=data.housing;
 row("Квартира",paid.length?data.housing_total:null,paid.length===1?"Учтено "+dateText(paid[0].date)+" · "+paid[0].wallet:paid.length?paid.length+" записей за период":data.last_housing?"Нет записи за период · последняя "+dateText(data.last_housing.date):"Нет записи за период",paid.length?"paid":"empty");
 for(const item of data.upcoming)row(item.title,item.amount,(item.overdue?"Срок наступил ":"План на ")+dateText(item.due)+(item.last?" · последний учёт "+dateText(item.last.date):""),item.overdue?"overdue":"planned");
 if(data.other_paid.length){
  const details=document.createElement("details");details.className="payment-details";const summary=document.createElement("summary");summary.textContent="Другие учтённые платежи";details.append(summary);
  for(const item of data.other_paid){const line=document.createElement("p");line.textContent=item.title+" · "+money(item.amount)+" · "+dateText(item.date)+" · "+item.wallet;details.append(line);}
  root.append(details);
 }
 const total=document.createElement("p");total.className="payment-total";total.textContent="Учтено за период: "+money(data.paid_total);root.append(total);
}
