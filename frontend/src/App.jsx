import { useState } from 'react'
import ChatView from './components/ChatView.jsx'
import AdminView from './components/AdminView.jsx'
import './App.css'

export default function App() {
  const [view, setView] = useState('chat')

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <span className="brand-mark">◆</span>
          <span className="brand-name">Refund Agent</span>
        </div>
        <nav className="tab-nav" role="tablist" aria-label="View selector">
          <button
            role="tab"
            aria-selected={view === 'chat'}
            className={`tab-btn ${view === 'chat' ? 'active' : ''}`}
            onClick={() => setView('chat')}
          >
            Customer Chat
          </button>
          <button
            role="tab"
            aria-selected={view === 'admin'}
            className={`tab-btn ${view === 'admin' ? 'active' : ''}`}
            onClick={() => setView('admin')}
          >
            Admin Dashboard
          </button>
        </nav>
      </header>

      <main className="app-main">
        {view === 'chat' ? <ChatView /> : <AdminView />}
      </main>
    </div>
  )
}
