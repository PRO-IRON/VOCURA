import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Caller } from './Caller'
import { Staff } from './Staff'
import { request, type Mode } from './api'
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
      .catch(() => setError('Reception service is unavailable.'))
    return () => window.removeEventListener('hashchange', updateWorkspace)
  }, [])

  return <>
    <header className="topbar">
      <a href="#patient" className="brand"><span className="brand-mark" aria-hidden="true"><i /><i /><i /></span> Vocura</a>
      <nav aria-label="Workspaces">
        <a href="#patient" aria-current={!staff ? 'page' : undefined}>Patient call</a>
        <a href="#staff" aria-current={staff ? 'page' : undefined}>Staff console</a>
      </nav>
    </header>
    <main>
      {error && <p className="error" role="alert">{error}</p>}
      <div hidden={staff}><Caller mode={mode} /></div>
      <div hidden={!staff}>{staffOpened && <Staff />}</div>
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
