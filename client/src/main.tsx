import { StrictMode } from 'react'
import { MotionConfig } from 'motion/react'
import { BrowserRouter } from 'react-router'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/work-sans'
import './index.css'
import App from './App.tsx'
import { VisitTracking } from './util/VisitTracking.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <VisitTracking />
      <MotionConfig reducedMotion="user">
        <App />
      </MotionConfig>
    </BrowserRouter>
  </StrictMode>,
)
