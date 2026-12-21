/* Small renderer for the hub pages: same markup as the design canvas (sc-for, sc-if, {{ }}). */
(function(){
  class DCLogic{
    constructor(p){this.props=p||{};this.state={}}
    setState(s){this.state=Object.assign({},this.state,typeof s==="function"?s(this.state):s);this.__render&&this.__render()}
  }
  window.DCLogic=DCLogic;
  function get(path,scope){
    path=path.trim();
    if(path==="true")return true;if(path==="false")return false;
    return path.split(".").reduce((o,k)=>o==null?undefined:o[k],scope);
  }
  const RX=/\{\{([^}]*)\}\}/g;
  function interp(str,scope){
    const m=str.match(/^\{\{([^}]*)\}\}$/);
    if(m)return get(m[1],scope);
    return str.replace(RX,(_,p)=>{const v=get(p,scope);return v==null?"":String(v)});
  }
  function render(tpl,scope){
    const frag=document.createDocumentFragment();
    tpl.childNodes.forEach(n=>{
      if(n.nodeType===3){frag.appendChild(document.createTextNode(interp(n.nodeValue,scope)));return}
      if(n.nodeType!==1)return;
      const tag=n.tagName.toLowerCase();
      if(tag==="sc-for"){
        const list=interp(n.getAttribute("list"),scope)||[];const as=n.getAttribute("as");
        list.forEach((item,i)=>{const s=Object.create(scope);s[as]=item;s.index=i;frag.appendChild(render(n,s))});return;
      }
      if(tag==="sc-if"){if(interp(n.getAttribute("value"),scope))frag.appendChild(render(n,scope));return}
      const el=n.namespaceURI&&n.namespaceURI!=="http://www.w3.org/1999/xhtml"?document.createElementNS(n.namespaceURI,n.tagName):document.createElement(n.tagName);
      for(const a of n.attributes){
        if(a.name.startsWith("hint-"))continue;
        if(/^on[a-z]+$/i.test(a.name)&&a.value.trim().startsWith("{{")){const fn=interp(a.value,scope);if(typeof fn==="function")el.addEventListener(a.name.slice(2).toLowerCase(),e=>{fn(e)});continue}
        const v=a.value.indexOf("{{")>=0?interp(a.value,scope):a.value;
        if(v===false||v==null)continue;
        if (v !== true && /^(href|src|xlink:href)$/i.test(a.name)) {
          let u; try { u=new URL(String(v),location.href); } catch(e) { continue; }
          const href=/^(href|xlink:href)$/i.test(a.name);
          if (!(u.protocol==="https:" || (u.origin===location.origin && /^https?:$/.test(u.protocol)) || (href && /^(mailto:|tel:)$/.test(u.protocol)))) continue;
        }
        el.setAttribute(a.name,v===true?"":v);
      }
      el.appendChild(render(tag==="template"?n.content:n,scope));
      frag.appendChild(el);
    });
    return frag;
  }
  window.dcMount=function(Component){
    const root=document.getElementById("dc-root");
    const tpl=document.createElement("div");tpl.innerHTML=document.getElementById("dc-tpl").innerHTML;
    const c=new Component({});
    c.__render=()=>{const vals=c.renderVals()||{};root.replaceChildren(render(tpl,vals))};
    c.__render();
    if(c.componentDidMount)c.componentDidMount();
    return c;
  };
})();
