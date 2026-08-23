import { useCallback, useEffect, useRef, useState } from 'react'
import { extractInfo } from './api/extract'
import { transcribeAudio } from './api/asr'
import { uploadAudio } from './api/upload'
import './App.css'

const MAX_RECORD_MS = 60_000

const EXAMPLE_DATA = {
  transcript: '我在杭州东站，朋友在西湖龙翔桥地铁站，帮我们找个中间的咖啡店',
  reply:
    '建议在星巴克（武林广场店）碰面，离你们两人差不多一样远，大约各 3 公里。店里环境安静，适合聊天等人。',
  pois: [
    {
      name: '星巴克（武林广场店）',
      address: '杭州市下城区武林广场地铁站附近',
      distance: '距路线中点约 320 米',
    },
  ],
}

function getWebmMimeType() {
  const candidates = ['audio/webm;codecs=opus', 'audio/webm']
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) ?? ''
}

function formatDuration(seconds) {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${String(secs).padStart(2, '0')}`
}

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function App() {
  const [isRecording, setIsRecording] = useState(false)
  const [elapsedSec, setElapsedSec] = useState(0)
  const [recordError, setRecordError] = useState('')
  const [recordedAudio, setRecordedAudio] = useState(null)
  const [uploadStatus, setUploadStatus] = useState('idle')
  const [uploadedFilename, setUploadedFilename] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [asrStatus, setAsrStatus] = useState('idle')
  const [asrError, setAsrError] = useState('')
  const [transcript, setTranscript] = useState('')
  const [extractStatus, setExtractStatus] = useState('idle')
  const [extracted, setExtracted] = useState(null)
  const [extractError, setExtractError] = useState('')

  const mediaRecorderRef = useRef(null)
  const mediaStreamRef = useRef(null)
  const chunksRef = useRef([])
  const mimeTypeRef = useRef('')
  const recordStartRef = useRef(0)
  const elapsedTimerRef = useRef(null)
  const maxDurationTimerRef = useRef(null)
  const pendingStopRef = useRef(false)
  const objectUrlRef = useRef('')

  const cleanupStream = useCallback(() => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop())
      mediaStreamRef.current = null
    }
  }, [])

  const clearTimers = useCallback(() => {
    if (elapsedTimerRef.current) {
      window.clearInterval(elapsedTimerRef.current)
      elapsedTimerRef.current = null
    }
    if (maxDurationTimerRef.current) {
      window.clearTimeout(maxDurationTimerRef.current)
      maxDurationTimerRef.current = null
    }
  }, [])

  const revokeObjectUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current)
      objectUrlRef.current = ''
    }
  }, [])

  const finalizeRecording = useCallback(
    async (blob) => {
      revokeObjectUrl()

      const url = URL.createObjectURL(blob)
      objectUrlRef.current = url

      const durationFromTimer = (Date.now() - recordStartRef.current) / 1000
      let duration = durationFromTimer

      try {
        duration = await new Promise((resolve, reject) => {
          const tempUrl = URL.createObjectURL(blob)
          const audio = new Audio()
          audio.preload = 'metadata'
          audio.onloadedmetadata = () => {
            const value = Number.isFinite(audio.duration) ? audio.duration : durationFromTimer
            URL.revokeObjectURL(tempUrl)
            resolve(value)
          }
          audio.onerror = () => {
            URL.revokeObjectURL(tempUrl)
            reject(new Error('无法读取录音时长'))
          }
          audio.src = tempUrl
        })
      } catch {
        duration = durationFromTimer
      }

      setRecordedAudio({
        url,
        blob,
        duration,
        size: blob.size,
        mimeType: blob.type || mimeTypeRef.current || 'audio/webm',
      })
    },
    [revokeObjectUrl],
  )

  const sendRecordingToBackend = useCallback(async (blob) => {
    setUploadStatus('uploading')
    setUploadError('')
    setUploadedFilename('')

    try {
      const result = await uploadAudio(blob, `recording-${Date.now()}.webm`)
      if (result?.success && result.filename) {
        setUploadStatus('success')
        setUploadedFilename(result.filename)
        return true
      }

      setUploadStatus('error')
      setUploadError('上传失败，后端未返回有效文件名')
      return false
    } catch {
      setUploadStatus('error')
      setUploadError('上传失败，请确认后端已在 8003 端口启动')
      return false
    }
  }, [])

  const applyTranscript = useCallback(async (text) => {
    const trimmed = text?.trim()
    if (!trimmed) {
      return
    }

    setTranscript(trimmed)
    setExtractStatus('loading')
    setExtractError('')
    setExtracted(null)

    try {
      const result = await extractInfo(trimmed)
      if (result?.success && result.address_a && result.address_b && result.category) {
        setExtracted({
          address_a: result.address_a,
          address_b: result.address_b,
          category: result.category,
        })
        setExtractStatus('success')
      } else {
        setExtractStatus('error')
        setExtractError('信息提取失败，请换种说法重试')
      }
    } catch (error) {
      const detail = error.response?.data?.detail
      const message = typeof detail === 'string'
        ? detail
        : '信息提取失败，请换种说法重试'
      setExtractStatus('error')
      setExtractError(message)
    }
  }, [])

  const recognizeSpeech = useCallback(async (blob) => {
    setAsrStatus('loading')
    setAsrError('')
    setTranscript('')

    try {
      const result = await transcribeAudio(blob, `recording-${Date.now()}.webm`)
      const text = result?.text?.trim()
      if (text) {
        setAsrStatus('success')
        return text
      }

      setAsrStatus('error')
      setAsrError('未识别到有效语音，请重试')
      return null
    } catch (error) {
      const detail = error.response?.data?.detail
      const message = typeof detail === 'string'
        ? detail
        : '语音识别失败，请重试'
      setAsrStatus('error')
      setAsrError(message)
      return null
    }
  }, [])

  const stopRecording = useCallback(() => {
    pendingStopRef.current = true
    clearTimers()
    setIsRecording(false)

    const recorder = mediaRecorderRef.current
    if (recorder && recorder.state !== 'inactive') {
      recorder.stop()
      return
    }

    cleanupStream()
    pendingStopRef.current = false
  }, [clearTimers, cleanupStream])

  const startRecording = useCallback(async () => {
    if (isRecording || mediaRecorderRef.current?.state === 'recording') {
      return
    }

    setRecordError('')
    setUploadStatus('idle')
    setUploadError('')
    setUploadedFilename('')
    setAsrStatus('idle')
    setAsrError('')
    setTranscript('')
    setExtractStatus('idle')
    setExtractError('')
    setExtracted(null)
    pendingStopRef.current = false

    const mimeType = getWebmMimeType()
    if (!mimeType) {
      setRecordError('当前浏览器不支持 webm 录音格式')
      return
    }

    mimeTypeRef.current = mimeType

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })

      if (pendingStopRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        pendingStopRef.current = false
        return
      }

      mediaStreamRef.current = stream
      chunksRef.current = []

      const recorder = new MediaRecorder(stream, { mimeType })
      mediaRecorderRef.current = recorder

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data)
        }
      }

      recorder.onstop = async () => {
        clearTimers()
        cleanupStream()

        const blob = new Blob(chunksRef.current, { type: mimeTypeRef.current })
        chunksRef.current = []
        mediaRecorderRef.current = null
        pendingStopRef.current = false

        if (blob.size === 0) {
          setRecordError('未录到有效音频，请重试')
          return
        }

        await finalizeRecording(blob)
        const uploaded = await sendRecordingToBackend(blob)
        if (!uploaded) {
          return
        }

        const asrText = await recognizeSpeech(blob)
        if (asrText) {
          await applyTranscript(asrText)
        }
      }

      recorder.onerror = () => {
        setRecordError('录音过程中发生错误，请重试')
        stopRecording()
      }

      recorder.start()
      recordStartRef.current = Date.now()
      setIsRecording(true)
      setElapsedSec(0)

      elapsedTimerRef.current = window.setInterval(() => {
        setElapsedSec(Math.floor((Date.now() - recordStartRef.current) / 1000))
      }, 200)

      maxDurationTimerRef.current = window.setTimeout(() => {
        stopRecording()
      }, MAX_RECORD_MS)
    } catch (error) {
      cleanupStream()
      pendingStopRef.current = false
      setIsRecording(false)

      if (error instanceof DOMException && error.name === 'NotAllowedError') {
        setRecordError('麦克风权限被拒绝，请在浏览器设置中允许访问')
      } else {
        setRecordError('无法启动录音，请检查麦克风是否可用')
      }
    }
  }, [applyTranscript, cleanupStream, clearTimers, finalizeRecording, isRecording, recognizeSpeech, sendRecordingToBackend, stopRecording])

  const handlePointerDown = (event) => {
    event.preventDefault()
    event.currentTarget.setPointerCapture(event.pointerId)
    startRecording()
  }

  const handlePointerUp = (event) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId)
    }
    stopRecording()
  }

  const handlePlayClick = () => {
    window.alert('播放功能下一步实现')
  }

  useEffect(() => {
    return () => {
      clearTimers()
      cleanupStream()
      revokeObjectUrl()
    }
  }, [clearTimers, cleanupStream, revokeObjectUrl])

  const recordButtonClassName = isRecording
    ? 'record-button record-button--recording'
    : 'record-button'

  return (
    <div className="app">
      <header className="app-header">
        <h1 className="app-title">语音约碰面</h1>
        <p className="app-subtitle">说出两个地点和想做什么，帮你找中间的碰面点</p>
      </header>

      <main className="app-main">
        <section className="record-section">
          <button
            type="button"
            className={recordButtonClassName}
            onPointerDown={handlePointerDown}
            onPointerUp={handlePointerUp}
            onPointerCancel={handlePointerUp}
            aria-label={isRecording ? '正在录音，松开结束' : '按住说话'}
            aria-pressed={isRecording}
          >
            <span className="record-button__icon" aria-hidden="true" />
            <span className="record-button__label">
              {isRecording ? '松开结束' : '按住说话'}
            </span>
          </button>
          <p className="record-hint">
            {isRecording
              ? `录制中 ${formatDuration(elapsedSec)} / ${formatDuration(MAX_RECORD_MS / 1000)}`
              : '最长 1 分钟'}
          </p>
          {recordError && <p className="record-error">{recordError}</p>}
        </section>

        {recordedAudio && (
          <section className="preview-section" aria-label="录音预览">
            <h2 className="preview-section__title">本次录音</h2>
            <div className="preview-card">
              <div className="preview-meta">
                <span>时长：{formatDuration(recordedAudio.duration)}</span>
                <span>大小：{formatFileSize(recordedAudio.size)}</span>
                <span>格式：{recordedAudio.mimeType}</span>
              </div>
              <audio className="preview-audio" controls src={recordedAudio.url}>
                您的浏览器不支持音频播放
              </audio>
            </div>
          </section>
        )}

        <section className="result-section" aria-label="识别与推荐结果">
          <h2 className="result-section__title">识别与推荐</h2>

          <div className="result-card">
            <h3 className="result-card__label">上传结果</h3>
            {uploadStatus === 'idle' && (
              <p className="result-card__text result-card__text--muted">录音完成后将自动上传到后端</p>
            )}
            {uploadStatus === 'uploading' && (
              <p className="result-card__text">正在上传音频…</p>
            )}
            {uploadStatus === 'success' && (
              <p className="result-card__text">
                上传成功，服务器文件名：
                <strong className="upload-filename">{uploadedFilename}</strong>
              </p>
            )}
            {uploadStatus === 'error' && (
              <p className="result-card__text result-card__text--error">{uploadError}</p>
            )}
          </div>

          <div className="result-card">
            <h3 className="result-card__label">你说的话</h3>
            {asrStatus === 'idle' && !transcript && (
              <p className="result-card__text result-card__text--muted">等待语音识别…</p>
            )}
            {asrStatus === 'loading' && (
              <p className="result-card__text">正在识别语音…</p>
            )}
            {asrStatus === 'error' && (
              <p className="result-card__text result-card__text--error">{asrError}</p>
            )}
            {transcript && <p className="result-card__text">{transcript}</p>}
          </div>

          <div className="result-card">
            <h3 className="result-card__label">提取信息</h3>
            {extractStatus === 'idle' && (
              <p className="result-card__text result-card__text--muted">识别完成后将自动提取地点和碰面类型</p>
            )}
            {extractStatus === 'loading' && (
              <p className="result-card__text">正在提取信息…</p>
            )}
            {extractStatus === 'error' && (
              <p className="result-card__text result-card__text--error">{extractError}</p>
            )}
            {extractStatus === 'success' && extracted && (
              <ul className="extract-list">
                <li className="extract-item">
                  <span className="extract-item__label">我的位置</span>
                  <strong className="extract-item__value">{extracted.address_a}</strong>
                </li>
                <li className="extract-item">
                  <span className="extract-item__label">朋友位置</span>
                  <strong className="extract-item__value">{extracted.address_b}</strong>
                </li>
                <li className="extract-item">
                  <span className="extract-item__label">碰面类型</span>
                  <strong className="extract-item__value">{extracted.category}</strong>
                </li>
              </ul>
            )}
          </div>

          <div className="result-card result-card--highlight">
            <h3 className="result-card__label">推荐回复</h3>
            <p className="result-card__text">{EXAMPLE_DATA.reply}</p>
          </div>

          <div className="result-card">
            <h3 className="result-card__label">推荐地点</h3>
            <ul className="poi-list">
              {EXAMPLE_DATA.pois.map((poi) => (
                <li key={poi.name} className="poi-item">
                  <strong className="poi-item__name">{poi.name}</strong>
                  <span className="poi-item__address">{poi.address}</span>
                  <span className="poi-item__distance">{poi.distance}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="play-row">
            <button
              type="button"
              className="play-button"
              onClick={handlePlayClick}
              aria-label="播放语音回复"
            >
              <span className="play-button__icon" aria-hidden="true" />
              播放语音回复
            </button>
          </div>
        </section>
      </main>
    </div>
  )
}

export default App
