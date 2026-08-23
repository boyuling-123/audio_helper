import './App.css'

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

function App() {
  const handleRecordClick = () => {
    window.alert('录音功能下一步实现')
  }

  const handlePlayClick = () => {
    window.alert('播放功能下一步实现')
  }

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
            className="record-button"
            onClick={handleRecordClick}
            aria-label="开始录音"
          >
            <span className="record-button__icon" aria-hidden="true" />
            <span className="record-button__label">按住说话</span>
          </button>
          <p className="record-hint">最长 1 分钟</p>
        </section>

        <section className="result-section" aria-label="识别与推荐结果">
          <h2 className="result-section__title">识别与推荐</h2>

          <div className="result-card">
            <h3 className="result-card__label">你说的话</h3>
            <p className="result-card__text">{EXAMPLE_DATA.transcript}</p>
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
