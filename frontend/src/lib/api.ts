const BASE='/api/v1';
export async function api<T>(path:string, init?:RequestInit):Promise<T>{const r=await fetch(BASE+path,{headers:{'Content-Type':'application/json',...(init?.headers||{})},...init});if(!r.ok){let e:any;try{e=await r.json()}catch{};throw new Error(e?.error?.message||`Request failed (${r.status})`)}return r.json()}
export type Skill={id:number;slug:string;name:string;description:string;category:string;latest_version:string;status:string;version_count:number};
