import { create } from "zustand";
import axiosInstance from "../services/api.js";

const useCostAnalysisStore = create((set) => ({

    // data
    costAnalysis: [],

    platformSummary: null,

    pagination: null,

    // ui states
    loading: false,

    error: null,

    // fetch all cost analysis
    getAllCostAnalysis: async (
        page = 1,
        limit = 10
    ) => {

        try {

            set({
                loading: true,
                error: null,
            });

            const response =
                await axiosInstance.get(
                    `/email/email-cost-analysis?page=${page}&limit=${limit}`
                );

            set({
                costAnalysis:
                    response.data.data || [],

                platformSummary:
                    response.data
                        .platform_summary || null,

                pagination:
                    response.data.pagination ||
                    null,

                loading: false,
            });

        } catch (error) {

            console.error(
                "Cost Analysis Error:",
                error
            );

            const errMsg =
                error.response?.data?.message ||
                error.response?.data?.error ||
                error.message ||
                "Failed to fetch cost analysis";

            set({
                loading: false,

                error:
                    typeof errMsg === "string"
                        ? errMsg
                        : JSON.stringify(errMsg),
            });
        }
    },

    // reset
    resetCostAnalysis: () => {

        set({
            costAnalysis: [],
            platformSummary: null,
            pagination: null,
            loading: false,
            error: null,
        });
    },
}));

export default useCostAnalysisStore;