import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/atkinson-hyperlegible-next'
import { Caller } from './Caller'
import { Staff } from './Staff'
import { request, type Mode } from './api'
import { BrandMark } from './icons'
import './styles.css'

function App() {
  const [staff, setStaff] = useState(window.location.hash === '#staff')
  const [staffOpened, setStaffOpened] = useState(staff)
  const [mode, setMode] = useState<Mode | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    function updateWorkspace() {
      const isStaff = window.location.hash === '#staff'
      setStaff(isStaff)
      if (isStaff) setStaffOpened(true)
    }
    window.addEventListener('hashchange', updateWorkspace)
    void request<{ mode: Mode }>('/healthz').then(result => setMode(result.mode))
      .catch(() => setError('Reception is unavailable right now. Please try again shortly, or ask at the front desk.'))
    return () => window.removeEventListener('hashchange', updateWorkspace)
  }, [])

  // The patient component stays mounted while staff view is open, so an active call is never dropped.
  return <div className={`app ${staff ? 'is-staff' : 'is-patient'}`}>
    <header className="topbar">
      <a href="#patient" className="brand" aria-label="Vocura hospital reception, home">
        <BrandMark size={32} />
        <span className="brand-text"><strong>Vocura</strong><span>Hospital reception</span></span>
      </a>
      <nav aria-label="Workspaces">
        <a href="#patient" aria-current={!staff ? 'page' : undefined}>Reception</a>
        <a href="#staff" aria-current={staff ? 'page' : undefined}>Staff console</a>
      </nav>
    </header>
    <main>
      {error && <p className="notice error app-error" role="alert">{error}</p>}
      <div hidden={staff}><Caller mode={mode} /></div>
      <div hidden={!staff}>{staffOpened && <Staff />}</div>
    </main>
  </div>
}

createRoot(document.getElementById('root')!).render(<App />)
