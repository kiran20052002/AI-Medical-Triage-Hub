import React from 'react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { LayoutDashboard, Bot, LogIn, LogOut, UserPlus, Stethoscope, Menu } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const Logo = () => (
  <Link to="/" className="flex items-center gap-3 group shrink-0">
    <div className="w-10 h-10 rounded-full border-[2.5px] border-white flex items-center justify-center">
      <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth="3" stroke="white" className="w-5 h-5">
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
      </svg>
    </div>
    <div className="flex flex-col leading-none">
      <span className="text-2xl font-extrabold text-white tracking-tight">Med Hub</span>
      <span className="text-[9px] font-semibold uppercase tracking-[0.18em] text-gray-500 mt-1">
        Powered by <span className="text-brand">AI Triage</span>
      </span>
    </div>
  </Link>
);

const NavItem = ({ to, active, icon: Icon, children }) => (
  <Link
    to={to}
    className={`flex items-center gap-2 px-4 py-2 rounded-full text-[15px] font-semibold transition-colors ${
    active ? 'text-white bg-white/10' : 'text-gray-400 hover:text-white'
    }`}
  >
    {Icon && <Icon size={16} />}
    {children}
  </Link>
);

const Layout = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const isFullScreen = ['/chat', '/chatbot'].includes(location.pathname);

  const getDashboardLink = () => {
    if (!user) return "/auth/login";
    if (user.role === 'admin') return "/dashboard/admin";
    if (user.role === 'doctor') return "/dashboard/doctor";
    return "/dashboard";
  };

  const canUseAssistant = user && (user.role === 'patient' || user.role === 'doctor');

  return (
    <div className="min-h-screen flex flex-col font-sans text-gray-300">
      {!isFullScreen && (
        <header className="sticky top-0 z-50 bg-black/85 border-b border-white/5">
          <nav className="flex items-center justify-between gap-4 px-4 md:px-8 py-2.5">
            <Logo />

            {/* Center pill nav */}
            {user && (
              <div className="hidden md:flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.02] p-1.5">
                <NavItem to={getDashboardLink()} active={location.pathname.includes('dashboard')} icon={LayoutDashboard}>
                  Dashboard
                </NavItem>
                {canUseAssistant && (
                  <NavItem to="/chatbot" active={location.pathname === '/chatbot'} icon={Bot}>
                    AI Assistant
                  </NavItem>
                )}
              </div>
            )}
            {!user && (
              <div className="hidden md:flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.02] p-1.5">
                <NavItem to="/auth/login" active={location.pathname === '/auth/login'}>Patients</NavItem>
                <NavItem to="/auth/doctor-login" active={location.pathname === '/auth/doctor-login'} icon={Stethoscope}>Doctors</NavItem>
                <NavItem to="/auth/admin-login" active={location.pathname === '/auth/admin-login'}>Admin</NavItem>
              </div>
            )}

            {/* Right side */}
            <div className="hidden md:flex items-center gap-3">
              {!user ? (
                <>
                  <Link to="/auth/login" className="flex items-center gap-2 rounded-full border border-white/10 px-5 py-2.5 text-[15px] font-semibold text-gray-300 hover:text-white hover:border-white/20 transition-colors">
                    <LogIn size={16} /> Login
                  </Link>
                  <Link to="/auth/signup" className="flex items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-[15px] font-semibold text-black transition">
                    <UserPlus size={16} /> Sign Up
                  </Link>
                </>
              ) : (
                <>
                  <div className="flex items-center gap-3 rounded-full border border-brand/40 bg-brand/5 pl-1.5 pr-4 py-1.5">
                    <div className="w-8 h-8 rounded-full bg-brand text-black font-bold flex items-center justify-center uppercase">
                      {user.email?.[0]}
                    </div>
                    <span className="text-sm font-semibold text-brand max-w-[140px] truncate">{user.email?.split('@')[0]}</span>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 border-l border-white/10 pl-3">{user.role}</span>
                  </div>
                  <button onClick={logout} className="flex items-center gap-2 rounded-full border border-white/10 px-4 py-2.5 text-sm font-semibold text-red-400 hover:bg-red-500/10 hover:border-red-500/30 transition-colors">
                    <LogOut size={16} /> Logout
                  </button>
                </>
              )}
            </div>

            {/* Mobile menu */}
            <div className="md:hidden dropdown dropdown-end">
              <label tabIndex={0} className="btn btn-ghost btn-circle border border-white/10">
                <Menu size={20} />
              </label>
              <ul tabIndex={0} className="menu menu-sm dropdown-content mt-3 z-[1] p-2 bg-black rounded-3xl w-56 border border-white/10">
                {user ? (
                  <>
                    <li><Link to={getDashboardLink()}>Dashboard</Link></li>
                    {canUseAssistant && <li><Link to="/chatbot">AI Assistant</Link></li>}
                    <div className="divider my-1"></div>
                    <li><button onClick={logout} className="text-red-400">Logout</button></li>
                  </>
                ) : (
                  <>
                    <li><Link to="/auth/login">Patient Login</Link></li>
                    <li><Link to="/auth/doctor-login">Doctor Login</Link></li>
                    <li><Link to="/auth/admin-login">Admin Login</Link></li>
                    <div className="divider my-1"></div>
                    <li><Link to="/auth/signup">Sign Up</Link></li>
                  </>
                )}
              </ul>
            </div>
          </nav>
        </header>
      )}

      <main className={`flex-grow ${isFullScreen ? 'pt-0' : 'pt-4'}`}>
        <Outlet />
      </main>

      {location.pathname === '/' && (
        <footer className="border-t border-white/5 bg-black/80 mt-auto">
          <div className="max-w-6xl mx-auto px-6 py-10 flex flex-col md:flex-row items-center justify-between gap-6">
            <Logo />
            <p className="text-sm text-gray-500">Intelligent Healthcare Coordination</p>
            <p className="text-xs text-gray-600">© {new Date().getFullYear()} Med Hub. All rights reserved.</p>
          </div>
        </footer>
      )}
    </div>
  );
};

export default Layout;
