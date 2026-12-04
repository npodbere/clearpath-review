import { Navigate, Route, Routes } from 'react-router'
import AppLayout from './components/AppLayout'
import HomePage from './pages/HomePage'
import PickerPage from './pages/PickerPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<PickerPage />} />
      <Route element={<AppLayout />}>
        <Route path="/home" element={<HomePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
