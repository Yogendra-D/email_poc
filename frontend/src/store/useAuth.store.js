import { create } from 'zustand';

const useAuthStore = create((set) => ({
    isAuthenticated: true,
    user: { _id: 'agent_user', name: 'Agent', email: 'agent@mstock.com' },
    isCheckingAuth: false,

    checkAuth: async () => {
        set({ isAuthenticated: true, isCheckingAuth: false });
    },

    login: async () => ({ success: true }),
    logout: async () => {},
    register: async () => ({ success: true }),
}));

export default useAuthStore;
