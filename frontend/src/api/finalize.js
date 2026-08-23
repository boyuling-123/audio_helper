import axios from 'axios'

const API_BASE_URL = 'http://localhost:8003'

export async function finalizeResult(payload) {
  const response = await axios.post(`${API_BASE_URL}/finalize`, payload)
  return response.data
}
