// All speech: speak() sentence by sentence, stop(), listen(), capability checks.
// Browser Web Speech API only, so it is free and needs no key.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
export const canListen = !!Recognition
export const canSpeak = 'speechSynthesis' in window

export const splitSentences = (text) =>
  String(text || '').split(/(?<=[.!?])\s+(?=[A-Z0-9"'(])/).map((s) => s.trim()).filter(Boolean)

let run = 0 // bumping it cancels whatever is being spoken
let timer = null
let finish = null
if (canSpeak) window.speechSynthesis.getVoices() // voices load late; this starts loading them

export function stop() {
  run += 1
  clearTimeout(timer)
  if (canSpeak) window.speechSynthesis.cancel()
  const done = finish
  finish = null
  done?.()
}

// Speaks one sentence per utterance (Chrome cuts off long ones) and reports the current index.
// onDone(completed) is called once, also when stopped.
export function speak(sentences, { rate = 1, onSentence = () => {}, onDone = () => {} } = {}) {
  stop()
  const mine = run
  finish = () => { onSentence(-1); onDone(false) }

  function say(index) {
    if (mine !== run) return
    if (index >= sentences.length) {
      finish = null
      onSentence(-1)
      onDone(true)
      return
    }
    onSentence(index)
    let moved = false
    const next = () => {
      if (moved || mine !== run) return
      moved = true
      clearTimeout(timer)
      say(index + 1)
    }
    // Reading-time estimate: drives captions when there is no voice, and rescues a lost onend.
    const estimate = (sentences[index].split(/\s+/).length / (2.5 * rate)) * 1000 + 1200
    const voices = canSpeak ? window.speechSynthesis.getVoices() : []
    if (!voices.length) {
      timer = setTimeout(next, estimate)
      return
    }
    const utterance = new SpeechSynthesisUtterance(sentences[index])
    utterance.voice = voices.find((v) => v.lang === 'en-IN') || voices.find((v) => v.lang.startsWith('en')) || null
    utterance.rate = rate
    utterance.onend = next
    utterance.onerror = next
    timer = setTimeout(next, estimate * 2)
    window.speechSynthesis.speak(utterance)
  }
  say(0)
}

const LISTEN_ERRORS = {
  'not-allowed': 'Microphone access was denied. Type your question instead.',
  'service-not-allowed': 'Microphone access was denied. Type your question instead.',
  'no-speech': 'I did not hear anything. Try again or type.',
  'audio-capture': 'No microphone was found. Type your question instead.',
  network: 'Speech recognition needs internet. Type your question instead.',
}

// Starts the mic (and silences speech, to avoid echo). Returns a function that stops it.
export function listen({ onText, onError, onEnd }) {
  stop()
  if (!canListen) {
    onError('This browser cannot recognise speech. Use Chrome, or type your question.')
    onEnd()
    return () => {}
  }
  const recognition = new Recognition()
  recognition.lang = 'en-IN'
  recognition.interimResults = true
  recognition.onresult = (event) => onText([...event.results].map((r) => r[0].transcript).join(' '))
  recognition.onerror = (event) => {
    if (event.error !== 'aborted') onError(LISTEN_ERRORS[event.error] || `Speech recognition failed: ${event.error}`)
  }
  recognition.onend = onEnd
  recognition.start()
  return () => recognition.stop()
}
