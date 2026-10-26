import React from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ProtectedRoute } from './components/common/ProtectedRoute';
import { Header } from './components/common/Header';
import { Login } from './pages/Login';
import { Signup } from './pages/Signup';
import { AcceptInvite } from './pages/AcceptInvite';
import { CustomerOrders } from './pages/CustomerOrders';
import { CustomerChat } from './pages/CustomerChat';
import { AgentPortal } from './pages/AgentPortal';
import { AdminPortal } from './pages/AdminPortal';

function AppLayout({ children }) {
    return (
        <div className="min-h-screen bg-paper text-ink flex flex-col font-sans">
            {children}
        </div>
    );
}

export function App() {
    return (
        <AuthProvider>
            <BrowserRouter>
                <AppLayout>
                    <main className="flex-1 flex flex-col">
                        <Routes>
                            {/* Public Auth Routes */}
                            <Route path="/login" element={<Login />} />
                            <Route path="/signup" element={<Signup />} />
                            <Route path="/accept-invite" element={<AcceptInvite />} />

                            {/* Customer Portal */}
                            <Route 
                                path="/orders" 
                                element={
                                    <ProtectedRoute allowedRoles={['customer']}>
                                        <CustomerOrders />
                                    </ProtectedRoute>
                                } 
                            />
                            <Route 
                                path="/claims" 
                                element={
                                    <ProtectedRoute allowedRoles={['customer']}>
                                        <CustomerOrders defaultTab="claims" />
                                    </ProtectedRoute>
                                } 
                            />
                            <Route 
                                path="/chat" 
                                element={
                                    <ProtectedRoute allowedRoles={['customer']}>
                                        <CustomerChat />
                                    </ProtectedRoute>
                                } 
                            />

                            {/* Support Agent Portal */}
                            <Route 
                                path="/agent/*" 
                                element={
                                    <ProtectedRoute allowedRoles={['agent', 'admin']}>
                                        <AgentPortal />
                                    </ProtectedRoute>
                                } 
                            />

                            {/* Admin Portal */}
                            <Route 
                                path="/admin/*" 
                                element={
                                    <ProtectedRoute allowedRoles={['admin']}>
                                        <AdminPortal />
                                    </ProtectedRoute>
                                } 
                            />

                            {/* Default Fallback */}
                            <Route path="/" element={<Navigate to="/login" replace />} />
                            <Route path="*" element={<Navigate to="/login" replace />} />
                        </Routes>
                    </main>
                </AppLayout>
            </BrowserRouter>
        </AuthProvider>
    );
}

export default App;
