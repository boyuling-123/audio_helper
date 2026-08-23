import axios from 'axios'

const API_BASE_URL = 'http://localhost:8003'

export async function transcribeAudio(blob, filename = 'recording.webm') {
  const formData = new FormData()
  formData.append('file', blob, filename)

  const response = await axios.post(`${API_BASE_URL}/asr`, formData)
  return response.data
}
