import { useState, useRef, useEffect } from 'react'
import { useVoiceChat } from '../hooks/useVoiceChat.js'
import './ChatView.css'

export default function ChatView() {
  const [sessionId, setSessionId] = useState(null)
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: "Hi, I'm here to help with your refund request. Could you share your Order ID to get started?",
    },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const scrollRef = useRef(null)

  const {
    isRecording,
    isProcessing: voiceProcessing,
    startRecording,
    stopRecording,
    error: voiceError,
  } = useVoiceChat(sessionId, setSessionId)

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, loading, voiceProcessing])

  async function handleMicClick() {
    if (isRecording) {
      const data = await stopRecording()
      if (data) {
        setMessages((prev) => [
          ...prev,
          { role: 'user', content: data.transcript, isVoice: true },
          { role: 'assistant', content: data.response, isVoice: true },
        ])
      } else if (voiceError) {
        setMessages((prev) => [
          ...prev,
          { role: 'assistant', content: voiceError, isError: true },
        ])
      }
    } else {
      startRecording()
    }
  }

  async function sendMessage() {
    const text = input.trim()
    if (!text || loading) return

    setMessages((prev) => [...prev, { role: 'user', content: text }])
    setInput('')
    setLoading(true)

    try {
      const res = await fetch('/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, session_id: sessionId }),
      })

      if (!res.ok) {
        throw new Error(`Request failed (${res.status})`)
      }

      const data = await res.json()
      setSessionId(data.session_id)
      setMessages((prev) => [...prev, { role: 'assistant', content: data.response }])
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: "Something went wrong reaching the support system. Please try again in a moment.",
          isError: true,
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  async function startNewSession() {
    if (sessionId) {
      try {
        await fetch(`/admin/session/${sessionId}`, { method: 'DELETE' })
      } catch {
        // best effort
      }
    }
    setSessionId(null)
    setMessages([
      {
        role: 'assistant',
        content: "Hi, I'm here to help with your refund request. Could you share your Order ID to get started?",
      },
    ])
  }

  return (
    <div className="chat-view">
      <div className="chat-panel">
        <div className="chat-panel-header">
          <div>
            <h2>Customer Support</h2>
            <p className="chat-subtitle">
              {sessionId ? `Session ${sessionId.slice(0, 8)}` : 'New conversation'}
            </p>
          </div>
          <button className="new-session-btn" onClick={startNewSession}>
            New conversation
          </button>
        </div>

        <div className="chat-messages" ref={scrollRef}>
          {messages.map((m, i) => (
            <div key={i} className={`msg-row ${m.role}`}>
              <div className={`msg-bubble ${m.role} ${m.isError ? 'error' : ''}`}>
                {m.isVoice && <span className="voice-badge">🎙</span>}
                {m.content}
              </div>
            </div>
          ))}
          {(loading || voiceProcessing) && (
            <div className="msg-row assistant">
              <div className="msg-bubble assistant typing">
                <span className="dot" />
                <span className="dot" />
                <span className="dot" />
              </div>
            </div>
          )}
        </div>

        <div className="chat-input-row">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Type your message..."
            rows={1}
          />
          <button
            className={`mic-btn ${isRecording ? 'recording' : ''}`}
            onClick={handleMicClick}
            disabled={loading || voiceProcessing}
            title={isRecording ? 'Stop recording' : 'Record voice message'}
            aria-label={isRecording ? 'Stop recording' : 'Record voice message'}
          >
            {isRecording ? '■' : '🎙'}
          </button>
          <button className="send-btn" onClick={sendMessage} disabled={!input.trim() || loading}>
            Send
          </button>
        </div>
      </div>
    </div>
  )
}