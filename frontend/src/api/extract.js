import axios from 'axios'

const API_BASE_URL = 'http://localhost:8003'

export async function extractInfo(text) {
  const response = await axios.post(`${API_BASE_URL}/extract`, { text })
  return response.data
}
