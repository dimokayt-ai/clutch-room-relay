import {createAuthClient} from '@neon/auth'
const auth=createAuthClient('https://ep-super-mud-bhgd55na.neonauth.c-10.eu-central-1.aws.neon.tech/neondb/auth')
const status=document.querySelector('#status'),ok=document.querySelector('#ok')
function fail(){status.textContent='Не удалось войти. Вернитесь в игру и повторите вход.';ok.hidden=true}
async function start(){
 const id=location.hash.slice(1)
 if(id){
   if(!/^[a-zA-Z0-9_-]{32}$/.test(id))return fail()
   sessionStorage.setItem('roomLogin',id)
   history.replaceState(null,'','/login')
   const result=await auth.signIn.social({provider:'google',callbackURL:location.origin+'/login'})
   if(result.error)fail()
   return
 }
 const ticket=sessionStorage.getItem('roomLogin')
 if(!ticket)return fail()
 const {data}=await auth.getSession()
 if(!data?.user)return fail()
 status.textContent='Аккаунт '+data.user.email+'. Подтвердите вход, только если открыли эту страницу из своей игры. Сверьте номер на экране игры — '+ticket.slice(-6)
 ok.hidden=false
 ok.onclick=async()=>{
   ok.disabled=true
   try{
    const token=await auth.getJWTToken()
    const result=await fetch('/account/bind',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({ticket})})
    if(!result.ok)return fail()
    sessionStorage.removeItem('roomLogin')
    status.textContent='Готово. Вернитесь в CLUTCH.'
    ok.hidden=true
   }catch{fail()}
 }
}
start().catch(fail)
