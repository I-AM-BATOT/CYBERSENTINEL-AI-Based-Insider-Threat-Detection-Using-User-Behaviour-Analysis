import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from '@/auth'
import Layout from '@/components/Layout'
import Alerts from '@/pages/Alerts'
import Analytics from '@/pages/Analytics'
import EmployeeDetail from '@/pages/EmployeeDetail'
import Employees from '@/pages/Employees'
import Live from '@/pages/Live'
import Monitor from '@/pages/Monitor'
import Login from '@/pages/Login'
import Overview from '@/pages/Overview'
import UserDetail from '@/pages/UserDetail'
import Users from '@/pages/Users'

function Protected() {
  const { user } = useAuth()
  return user ? <Layout /> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected />}>
            <Route index element={<Monitor />} />
            <Route path="overview" element={<Overview />} />
            <Route path="alerts" element={<Alerts />} />
            <Route path="users" element={<Users />} />
            <Route path="users/:id" element={<UserDetail />} />
            <Route path="employees" element={<Employees />} />
            <Route path="employees/:id" element={<EmployeeDetail />} />
            <Route path="live" element={<Live />} />
            <Route path="analytics" element={<Analytics />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
