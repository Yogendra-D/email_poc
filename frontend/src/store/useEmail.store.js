import { create } from "zustand";
import axiosInstance from "../services/api.js";

// Generate a session ID that persists for the browser tab lifetime
const _initialSessionId = crypto.randomUUID();

const useEmailStore = create((set, get) => ({
    emailResponse: null,
    emailContent: "",
    files: [],
    loading: false,
    error: null,
    sessionId: _initialSessionId,
    chatHistory: [],   // [ { question, answer, timestamp } ]

    setEmailContent: (value) => set({ emailContent: value }),
    setEmailResponse: (response) => set({ emailResponse: response }),

    addFiles: (newFile) => {
        set((state) => {
            const filtered = state.files.filter((file) => {
                if (newFile.type.startsWith("image/") && file.type.startsWith("image/")) return false;
                if (newFile.type === "application/pdf" && file.type === "application/pdf") return false;
                if (newFile.type.startsWith("audio/") && file.type.startsWith("audio/")) return false;
                return true;
            });
            return { files: [...filtered, newFile] };
        });
    },

    removeFile: (index) => {
        set((state) => ({ files: state.files.filter((_, i) => i !== index) }));
    },

    resetAll: () => {
        set({ emailResponse: null, emailContent: "", files: [], loading: false, error: null });
    },

    // Start a brand new conversation — clears history and gets a new session ID
    newConversation: async (user_id) => {
        const { sessionId } = get();
        try {
            await axiosInstance.delete(`/session/${user_id || "agent_user"}/${sessionId}`);
        } catch (_) {}
        set({
            sessionId: crypto.randomUUID(),
            chatHistory: [],
            emailResponse: null,
            emailContent: "",
            files: [],
            error: null,
        });
    },

    generateEmails: async (user_id) => {
        try {
            set({ loading: true, error: null });

            const { emailContent, files, sessionId } = get();

            if (!emailContent.trim() && files.length === 0) {
                set({ loading: false, error: "Please provide email or files" });
                return;
            }

            const formData = new FormData();
            formData.append("user_id", user_id || "agent_user");
            formData.append("session_id", sessionId);
            if (emailContent.trim()) formData.append("email_content", emailContent);
            files.forEach((file) => formData.append("files", file));

            const response = await axiosInstance.post("/email/upload", formData, {
                headers: { "Content-Type": "multipart/form-data" },
            });

            const data = response.data?.response || response.data || {};
            const mapped = {
                output: data.output || "",
                multi_intent: data.multi_intent || "—",
                multi_lingual: data.multi_lingual || "—",
                sentiment_analysis: data.sentiment_analysis || "—",
                context: data.context || [],
                cost_analysis: data.Cost_analysis || [],
                rate_limit_info: data.rate_limit_info || {},
                timestamps_data: data.timestamps && (data.timestamps.email_generation_start || data.timestamps.total_start)
                    ? {
                        email_generation_start: data.timestamps.email_generation_start || data.timestamps.total_start,
                        email_generation_end: data.timestamps.email_generation_end || data.timestamps.total_end,
                    }
                    : null,
                detected_category: data.detected_category || "General",
                deep_link: data.deep_link || null,
                _original_email: emailContent,
            };

            // Append to local chat history
            set((state) => ({
                emailResponse: mapped,
                loading: false,
                chatHistory: [
                    ...state.chatHistory,
                    {
                        question: emailContent,
                        answer: data.output || "",
                        timestamp: new Date().toLocaleTimeString(),
                    },
                ],
            }));

        } catch (error) {
            console.error(error);

            // Special handling for rate limit (HTTP 429)
            if (error.response?.status === 429) {
                const detail = error.response?.data?.detail || {};
                const waitSec = detail.wait_seconds || 60;
                const mins = Math.ceil(waitSec / 60);
                set({
                    loading: false,
                    error: `Rate limit reached. You can send 5 queries every 3 minutes. Please wait ${waitSec} seconds (about ${mins} min) before trying again.`,
                });
                return;
            }

            const errMsg =
                error.response?.data?.detail ||
                error.response?.data?.message ||
                error.response?.data?.error ||
                error.message ||
                "Something went wrong";
            set({
                loading: false,
                error: typeof errMsg === "string" ? errMsg : JSON.stringify(errMsg),
            });
        }
    },
}));

export default useEmailStore;
