import { create } from "zustand";
import axiosInstance from "../services/api.js";

const useFeedbackStore = create((set) => ({
    submitting: false,
    submitted: false,
    error: null,
    lastResult: null,

    submitFeedback: async ({ question, bot_response, agent_response, action, rating, user_id, manual_feedback, tags }) => {
        set({ submitting: true, error: null, submitted: false });
        try {
            const res = await axiosInstance.post("/feedback", {
                question,
                bot_response,
                agent_response,
                action,
                rating,
                user_id: user_id || "agent_user",
                manual_feedback: manual_feedback || null,
                tags: tags || [],
            });
            set({ submitting: false, submitted: true, lastResult: res.data });
            setTimeout(() => set({ submitted: false }), 3000);
        } catch (err) {
            set({
                submitting: false,
                error: err.response?.data?.detail || err.message || "Feedback failed",
            });
        }
    },

    reset: () => set({ submitting: false, submitted: false, error: null, lastResult: null }),
}));

export default useFeedbackStore;
