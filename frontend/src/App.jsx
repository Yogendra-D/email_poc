import React, { useEffect } from 'react';

import Navbar from './components/Navbar';
import Main from './pages/Main';
import AuthPage from './pages/Login';
import Dashboard from './pages/Dashboard';
import { useState } from 'react';

import { useThemeStore } from './store/useTheme.store';
import useAuthStore from './store/useAuth.store';

import { Toaster } from 'react-hot-toast';
import { FiLoader } from 'react-icons/fi';

function App() {
  const [currentView, setCurrentView] = useState("analyzer");
  const { theme, toggleTheme } = useThemeStore();

  const {
    checkAuth,
    isCheckingAuth,
    isAuthenticated,
    user,
  } = useAuthStore();

  
  
  useEffect(() => {
    checkAuth();
  }, []);
  
  if (isCheckingAuth) return (
      <div className='flex items-center justify-center h-screen'>
        <FiLoader className="size-10 animate-spin" />
      </div>
    )

  return (
    <div>

      <Toaster position="top-right" />

      {
        isAuthenticated ? (
          <>
            <Navbar
              theme={theme}
              toggleTheme={toggleTheme}
              user={user}
              currentView={currentView}
              onNavigate={setCurrentView}
            />

            {currentView === "admin" ? (
              <Dashboard theme={theme} onBack={() => setCurrentView("analyzer")} />
            ) : (
              <Main theme={theme} />
            )}
          </>
        ) : (
          <AuthPage />
        )
      }
    </div>
  );
}

export default App;