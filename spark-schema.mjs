export function encodeItems(cart,catalog){
 if(!Array.isArray(cart)||!cart.length||cart.length>50)throw Error('Choose 1 to 50 items.');
 return cart.map(raw=>{
 const item=catalog.items[String(raw.id)];if(!item)throw Error('Menu item not found.');
 const match=Object.entries(item.sizes).find(([,s])=>s.label===raw.size);if(!match)throw Error('Size unavailable.');
 const [sizeKey,s]=match;const qty=raw.qty;if(!Number.isInteger(qty)||qty<1||qty>20)throw Error('Quantity must be a whole number from 1 to 20.');
 const regular={},addons={};let cooking,flavour;const seen=new Set();
 for(const label of raw.choices||[]){
 if(seen.has(label))throw Error('Duplicate option.');seen.add(label);
 const r=Object.entries(catalog.regular).find(([,n])=>n===label);
 const a=Object.entries(s.addons||{}).find(([,v])=>v.label===label);
 if(item.cat==='Build Your Own'&&r)regular[r[0]]=true;
 else if(a)addons[a[0]]=true;
 else if(item.cat==='Panzerotti'&&['Oven baked','Deep fried'].includes(label)&&!cooking)cooking=label;
 else if(item.cat==='Wings'&&['Mild','Medium','Hot','BBQ','Honey Garlic'].includes(label)&&!flavour)flavour=label;
 else throw Error('Selected option is unavailable.');
 }
 if(item.cat==='Panzerotti'&&!cooking)throw Error('Select a cooking method.');
 if(item.cat==='Wings'&&!flavour)throw Error('Select a wings flavour.');
 const notes=String(raw.notes||'').trim();if(notes.length>300||(item.cat==='Specials'&&!notes))throw Error('Enter your choices for the special.');
 const regularCount=Object.keys(regular).length;
 const addonsTotal=Object.keys(addons).reduce((n,k)=>n+s.addons[k].price,0);
 const unit=s.base+addonsTotal+Math.min(regularCount,5)*s.regularFirst+Math.max(0,regularCount-5)*s.regularExtra;
 const line={id:item.id,name:item.name,description:item.description,sizeKey,size:s.label,qty,unit,lineTotal:qty*unit,notes,regularCount,addonsTotal};
 if(regularCount)line.regular=regular;if(Object.keys(addons).length)line.addons=addons;if(cooking)line.cooking=cooking;if(flavour)line.flavour=flavour;
 return line;
 });
}
export function makeOrder(raw,catalog,uid,timestamp,mode){
 const items=encodeItems(raw.items,catalog),c=raw.customer;
 const customer={name:String(c.name||'').trim(),phone:String(c.phone||'').trim(),fulfillment:c.fulfillment,address:c.fulfillment==='Delivery'?String(c.address||'').trim():'',notes:String(c.notes||'').trim()};
 if(!customer.name||customer.name.length>100||customer.phone.length<7||customer.phone.length>40||customer.address.length>250||customer.notes.length>500||!['Pickup','Delivery'].includes(customer.fulfillment)||(customer.fulfillment==='Delivery'&&!customer.address))throw Error('Please check the customer and delivery details.');
 const subtotal=items.reduce((n,x)=>n+x.lineTotal,0),tax=Math.round(subtotal*14/100);
 if(subtotal+tax>1000000)throw Error('Please call the restaurant for this large order.');
 return {id:raw.requestId,number:raw.requestId,ownerUid:uid,createdAt:timestamp,customer,items,subtotal,tax,total:subtotal+tax,done:false,demo:mode!=='live'};
}
export function displayOrder(id,order,catalog){
 const items=Object.values(order.items||{}).map(i=>({...i,choices:[...Object.keys(i.regular||{}).map(k=>catalog.regular[k]),...Object.keys(i.addons||{}).map(k=>catalog.items[i.id].sizes[i.sizeKey].addons[k].label),i.cooking,i.flavour].filter(Boolean)}));
 return {...order,id,number:id.slice(0,8).toUpperCase(),items};
}
export function stable(value){if(Array.isArray(value))return '['+value.map(stable).join(',')+']';if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+stable(value[k])).join(',')+'}';return JSON.stringify(value);}
