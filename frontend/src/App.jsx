import React, { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute } from './components/common/ProtectedRoute';
import { Login } from './pages/Login';
import { Signup } from './pages/Signup';
import { AcceptInvite } from './pages/AcceptInvite';

const CustomerOrders = lazy(() => import('./pages/CustomerOrders').then(module => ({ default: module.CustomerOrders })));
const CustomerChat = lazy(() => import('./pages/CustomerChat').then(module => ({ default: module.CustomerChat })));
const AgentPortal = lazy(() => import('./pages/AgentPortal').then(module => ({ default: module.AgentPortal })));
const AdminPortal = lazy(() => import('./pages/AdminPortal').then(module => ({ default: module.AdminPortal })));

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
                        <Suspense fallback={<p role="status" className="p-6 text-sm text-slate">Loading…</p>}>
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
                        </Suspense>
                    </main>
                </AppLayout>
            </BrowserRouter>
        </AuthProvider>
    );
}

export default App;
