import { Link, useLocation, Outlet, useNavigate } from 'react-router-dom';

export function Layout() {
  const location = useLocation();
  const navigate = useNavigate();

  const menuItems = [
    { name: 'Dashboard', path: '/' },
    { name: 'Clients', path: '/clients' },
    { name: 'Accounts', path: '/accounts' },
    { name: 'Licenses', path: '/licenses' },
    { name: 'Releases', path: '/releases' },
    { name: 'Validation Logs', path: '/logs' },
    { name: 'Settings', path: '/settings' },
  ];

  const handleLogout = () => {
    localStorage.removeItem('token');
    navigate('/login');
  };

  return (
    <div className="flex h-screen bg-slate-800 text-white font-inter">
      {/* Sidebar */}
      <aside className="w-60 bg-slate-950 flex flex-col rounded-none">
        <div className="p-4 border-b border-slate-600">
          <h1 className="text-xl font-bold">EA Admin</h1>
        </div>
        <nav className="flex-1 p-2">
          <ul className="space-y-1">
            {menuItems.map((item) => {
              const isActive = location.pathname === item.path || (item.path !== '/' && location.pathname.startsWith(item.path));
              return (
                <li key={item.path}>
                  <Link
                    to={item.path}
                    className={`block px-4 py-2 rounded-none hover:bg-slate-700 transition-colors ${
                      isActive ? 'bg-blue-500 text-white' : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    {item.name}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col h-screen overflow-hidden">
        {/* Topbar */}
        <header className="h-16 bg-slate-700 border-b border-slate-600 flex items-center justify-end px-6 rounded-none">
          <button 
            onClick={handleLogout}
            className="text-slate-400 hover:text-white rounded-none"
          >
            Logout
          </button>
        </header>
        
        {/* Page Content */}
        <div className="flex-1 overflow-auto p-6 bg-slate-800">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
