import { useState, useRef, useCallback } from 'react'

export function useVoiceChat(sessionId, setSessionId) {
  const [isRecording, setIsRecording] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)
  const [lastTurn, setLastTurn] = useState(null)
  const [error, setError] = useState(null)

  const mediaRecorderRef = useRef(null)
  const chunksRef = useRef([])
  const audioElRef = useRef(null)

  const startRecording = useCallback(async () => {
    setError(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mimeType = MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : 'audio/mp4'
      const recorder = new MediaRecorder(stream, { mimeType })
      chunksRef.current = []

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data)
      }

      mediaRecorderRef.current = recorder
      recorder.start()
      setIsRecording(true)
    } catch (err) {
      setError('Microphone access denied or unavailable.')
    }
  }, [])

  const stopRecording = useCallback(() => {
    const recorder = mediaRecorderRef.current
    if (!recorder) return

    return new Promise((resolve) => {
      recorder.onstop = async () => {
        recorder.stream?.getTracks?.().forEach((t) => t.stop())
        setIsRecording(false)
        setIsProcessing(true)

        const blob = new Blob(chunksRef.current, { type: recorder.mimeType })
        const formData = new FormData()
        formData.append('audio', blob, 'recording.webm')
        if (sessionId) formData.append('session_id', sessionId)

        try {
          const res = await fetch('/voice-chat', { method: 'POST', body: formData })
          if (!res.ok) throw new Error(`Voice chat failed (${res.status})`)
          const data = await res.json()

          setSessionId?.(data.session_id)
          setLastTurn(data)

          const audioRes = await fetch(data.audio_url)
          const audioBlob = await audioRes.blob()
          const audioUrl = URL.createObjectURL(audioBlob)

          if (audioElRef.current) {
            audioElRef.current.pause()
          }
          const audioEl = new Audio(audioUrl)
          audioElRef.current = audioEl
          audioEl.play().catch(() => {})

          resolve(data)
        } catch (err) {
          setError(err.message || 'Voice request failed.')
          resolve(null)
        } finally {
          setIsProcessing(false)
        }
      }
      recorder.stop()
    })
  }, [sessionId, setSessionId])

  return { isRecording, isProcessing, startRecording, stopRecording, lastTurn, error }
}