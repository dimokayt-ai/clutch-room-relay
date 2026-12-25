import {createAuthClient} from '@neon/auth'

const auth=createAuthClient('https://ep-super-mud-bhgd55na.neonauth.c-10.eu-central-1.aws.neon.tech/neondb/auth', {
  fetchOptions:{credentials:'include'}
})
const status=document.querySelector('#status'),ok=document.querySelector('#ok')
function fail(message) {
  status.textContent=message+' Вернитесь в CLUTCH и повторите вход.'
  ok.hidden=true
}
const delay=()=>new Promise(resolve=>setTimeout(resolve,1500))
async function getSession() {
  for(let i=0;i<3;i++) {
    try {
      const result=await auth.getSession()
      if(!result.error || (result.error.status && result.error.status<500))return result
      if(i===2)return result
    } catch(error) {if(i===2)throw error}
    await delay()
  }
}
async function bind(ticket,token) {
  for(let i=0;i<3;i++) {
    try {
      const result=await fetch('/account/bind',{
        method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
        body:JSON.stringify({ticket})
      })
      if(result.status<500 || i===2)return result
    } catch(error) {if(i===2)throw error}
    await delay()
  }
}
async function start() {
  const url=new URL(location.href)
  const id=url.hash.slice(1)
  if(id) {
    if(!/^[a-zA-Z0-9_-]{32}$/.test(id))return fail('Неверный билет входа.')
    sessionStorage.setItem('roomLogin',id)
    history.replaceState(null,'','/login')
    status.textContent='Переходим в Google…'
    // Neon returns a one-time session verifier to the callback. This works
    // without relying on third-party cookies being available to this page.
    const callback=new URL('/auth/callback',location.origin)
    callback.searchParams.set('neon_popup','1')
    callback.searchParams.set('neon_popup_callback',location.origin+'/login')
    const {data,error}=await auth.signIn.social({
      provider:'google',callbackURL:callback.href,disableRedirect:true
    })
    if(error || !data?.url)return fail('Не удалось начать вход Google.')
    const target=new URL(data.url)
    if(target.origin!=='https://ep-super-mud-bhgd55na.neonauth.c-10.eu-central-1.aws.neon.tech')
      return fail('Некорректный адрес входа.')
    location.assign(target.href)
    return
  }
  const ticket=sessionStorage.getItem('roomLogin')
  if(!ticket)return fail('Билет входа потерян.')
  if(url.searchParams.has('auth_error'))return fail('Google не подтвердил вход.')
  const {data,error}=await getSession()
  if(error || !data?.user || !data?.session?.token)
    return fail('Не удалось получить сессию Neon.')
  status.textContent='Аккаунт '+data.user.email+'. Сверьте номер на экране игры — '+ticket.slice(-6)
  ok.hidden=false
  ok.onclick=async()=>{
    ok.disabled=true
    try {
      const result=await bind(ticket,data.session.token)
      if(!result.ok)return fail('Сервер отклонил подтверждение (код '+result.status+').')
      sessionStorage.removeItem('roomLogin')
      status.textContent='Готово. Вернитесь в CLUTCH.'
      ok.hidden=true
    } catch {fail('Нет связи с сервером CLUTCH.')}
  }
}
start().catch(()=>fail('Ошибка авторизации.'))
