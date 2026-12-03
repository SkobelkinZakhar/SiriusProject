(() => {
  function updateCredit() {
    const existing = document.getElementById('sirius-home-credit')
    if (location.pathname !== '/') {
      existing?.remove()
      return
    }
    if (existing) return
    const footer = document.querySelector('#app footer')
    if (!footer) return
    const name = document.querySelector('meta[name="sirius-credit-name"]')?.content
    const email = document.querySelector('meta[name="sirius-credit-email"]')?.content
    if (!name || !email) return
    const credit = document.createElement('p')
    credit.id = 'sirius-home-credit'
    credit.className = 'text-center text-sm pb-5'
    credit.append(`Разработка сайта ${name}`, document.createElement('br'))
    const link = document.createElement('a')
    link.href = `mailto:${email}`
    link.textContent = email
    link.className = 'underline'
    credit.append(link)
    footer.append(credit)
  }

  new MutationObserver(updateCredit).observe(document.getElementById('app'), { childList: true, subtree: true })
  window.addEventListener('popstate', updateCredit)
  updateCredit()
})()
