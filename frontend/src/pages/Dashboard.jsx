import React, { useEffect, useState } from "react";
import {
  FiCheckCircle, FiXCircle, FiTrendingUp, FiServer, FiActivity,
  FiStar, FiDatabase, FiRefreshCw, FiArrowLeft, FiAlertCircle, FiDownloadCloud
} from "react-icons/fi";
import toast from "react-hot-toast";
import axiosInstance from "../services/api";

function Dashboard({ theme, onBack }) {
  const isDark = theme === "dark";
  const [queue, setQueue] = useState([]);
  const [cacheStats, setCacheStats] = useState({ enabled: false, cached_count: 0 });
  const [loading, setLoading] = useState(true);
  const [exportStats, setExportStats] = useState(null);

  // Fetch all dashboard stats and data
  const fetchData = async () => {
    setLoading(true);
    try {
      const queueRes = await axiosInstance.get("/rlhf/queue");
      setQueue(queueRes.data?.data || []);
      
      const cacheRes = await axiosInstance.get("/cache/stats");
      setCacheStats(cacheRes.data || { enabled: false, cached_count: 0 });
    } catch (err) {
      console.error(err);
      toast.error("Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // Approve a pending review item (injects to Milvus)
  const handleApprove = async (id) => {
    try {
      await axiosInstance.post(`/rlhf/queue/${id}/approve`);
      toast.success("Feedback approved and injected to Milvus vector DB!");
      setQueue((prev) => prev.filter((item) => item.id !== id));
    } catch (err) {
      console.error(err);
      toast.error("Failed to approve item.");
    }
  };

  // Reject a pending review item
  const handleReject = async (id) => {
    try {
      await axiosInstance.post(`/rlhf/queue/${id}/reject`);
      toast.success("Feedback item rejected and removed.");
      setQueue((prev) => prev.filter((item) => item.id !== id));
    } catch (err) {
      console.error(err);
      toast.error("Failed to reject item.");
    }
  };

  // Flush Redis Q&A cache
  const handleFlushCache = async () => {
    try {
      const res = await axiosInstance.post("/cache/flush");
      toast.success(res.data?.message || "Redis cache cleared.");
      setCacheStats((prev) => ({ ...prev, cached_count: 0 }));
    } catch (err) {
      console.error(err);
      toast.error("Failed to flush cache.");
    }
  };

  // Export SFT and DPO training sets
  const handleExport = async () => {
    try {
      const res = await axiosInstance.get("/rlhf/export");
      setExportStats(res.data);
      toast.success("Training datasets compiled and saved to server /feedback/ folder!");
    } catch (err) {
      console.error(err);
      toast.error("Failed to export training datasets.");
    }
  };

  // Compute metrics
  const pendingCount = queue.filter(item => item.status === "pending").length;
  const avgRating = queue.length 
    ? (queue.reduce((acc, curr) => acc + (curr.rating || 0), 0) / queue.length).toFixed(1)
    : "—";

  return (
    <div className={`w-full min-h-screen px-8 py-6 transition-all duration-300 ${
      isDark ? "bg-[#020817] text-white" : "bg-[#eef3f9] text-gray-800"
    }`}>
      {/* Header */}
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-4">
          <button 
            onClick={onBack}
            className={`p-2 rounded-xl border transition-all ${
              isDark ? "bg-[#13253d] border-[#2b4566] text-white hover:bg-[#1b3554]"
                     : "bg-white border-gray-300 text-gray-700 hover:bg-gray-100"
            }`}
          >
            <FiArrowLeft size={18} />
          </button>
          <h1 className="text-3xl font-bold tracking-tight">RLHF & Optimization Dashboard</h1>
        </div>
        <button 
          onClick={fetchData}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl border text-sm transition-all ${
            isDark ? "bg-[#13253d] border-[#2b4566] text-white hover:bg-[#1b3554]"
                   : "bg-white border-gray-300 text-gray-700 hover:bg-gray-100"
          }`}
        >
          <FiRefreshCw size={15} className={loading ? "animate-spin" : ""} />
          Refresh Stats
        </button>
      </div>

      {/* Metrics Row */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
        }`}>
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-medium opacity-70">Pending RLHF Reviews</span>
            <FiActivity className="text-orange-500" size={20} />
          </div>
          <p className="text-3xl font-bold">{pendingCount}</p>
        </div>

        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
        }`}>
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-medium opacity-70">Redis Cached Answers</span>
            <FiServer className="text-blue-500" size={20} />
          </div>
          <p className="text-3xl font-bold">{cacheStats.cached_count}</p>
          <p className="text-xs mt-1 opacity-60">Status: {cacheStats.enabled ? "Enabled" : "Disabled"}</p>
        </div>

        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
        }`}>
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-medium opacity-70">Average Correction Rating</span>
            <FiStar className="text-yellow-500" size={20} />
          </div>
          <p className="text-3xl font-bold">{avgRating} <span className="text-sm font-normal opacity-60">/ 5</span></p>
        </div>

        <div className={`p-5 rounded-2xl border shadow-sm ${
          isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
        }`}>
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-medium opacity-70">Total Queue History</span>
            <FiDatabase className="text-purple-500" size={20} />
          </div>
          <p className="text-3xl font-bold">{queue.length}</p>
        </div>
      </div>

      {/* Main Content Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        
        {/* Pending Items Column */}
        <div className="lg:col-span-2 flex flex-col gap-6">
          <div className={`rounded-2xl border shadow-sm p-6 ${
            isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
          }`}>
            <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
              <FiCheckCircle className="text-green-500" />
              Pending Human Corrections Queue
            </h2>

            {loading ? (
              <p className="text-center py-10 opacity-70">Loading queue items...</p>
            ) : queue.filter(item => item.status === "pending").length === 0 ? (
              <div className="text-center py-10 opacity-70 flex flex-col items-center gap-2">
                <FiCheckCircle size={36} className="text-green-400" />
                <p>No feedback items pending review!</p>
                <p className="text-xs">Corrections submitted by agents will appear here.</p>
              </div>
            ) : (
              <div className="flex flex-col gap-4 max-h-[60vh] overflow-y-auto pr-2">
                {queue.filter(item => item.status === "pending").map((item) => (
                  <div 
                    key={item.id} 
                    className={`p-4 rounded-xl border flex flex-col gap-3 transition-all ${
                      isDark ? "bg-[#0b1b30] border-[#1e324a]" : "bg-gray-50 border-gray-200"
                    }`}
                  >
                    <div className="flex items-start justify-between">
                      <div>
                        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                          item.quality === "avoid" ? "bg-red-900/30 text-red-400" : "bg-green-900/30 text-green-400"
                        }`}>
                          {item.quality?.toUpperCase() || "PENDING"}
                        </span>
                        <p className="text-xs mt-1.5 opacity-60">Submitted at: {new Date(item.created_at).toLocaleString()}</p>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span className="text-sm font-semibold">{item.rating}</span>
                        <FiStar size={14} className="text-yellow-500 fill-current" />
                      </div>
                    </div>

                    <div className="text-sm">
                      <p className="font-semibold opacity-90">User Query:</p>
                      <p className="opacity-70 italic">"{item.question}"</p>
                    </div>

                    {item.bot_response && (
                      <div className="text-sm">
                        <p className="font-semibold text-red-400">Rejected Bot Reply:</p>
                        <p className="opacity-70 line-through text-xs max-h-16 overflow-y-auto">{item.bot_response}</p>
                      </div>
                    )}

                    <div className="text-sm">
                      <p className="font-semibold text-green-400">Proposed Correction:</p>
                      <p className="opacity-80 max-h-24 overflow-y-auto">{item.agent_response || item.answer}</p>
                    </div>

                    {item.manual_feedback && (
                      <div className="text-xs p-2 rounded bg-yellow-500/10 border border-yellow-500/20 text-yellow-300">
                        <strong>Agent Note:</strong> {item.manual_feedback}
                      </div>
                    )}

                    {item.tags?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mt-1">
                        {item.tags.map((tag, i) => (
                          <span key={i} className="text-[10px] px-2 py-0.5 rounded bg-blue-500/20 text-blue-300">
                            {tag}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="flex items-center justify-end gap-3 mt-3 pt-3 border-t border-gray-700/50">
                      <button 
                        onClick={() => handleReject(item.id)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-red-500 hover:bg-red-500/10 border border-transparent hover:border-red-500/20 transition-all"
                      >
                        <FiXCircle size={14} />
                        Discard
                      </button>
                      <button 
                        onClick={() => handleApprove(item.id)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-green-600 hover:bg-green-700 text-white shadow-sm transition-all"
                      >
                        <FiCheckCircle size={14} />
                        Approve & Save
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Optimizations Control Column */}
        <div className="flex flex-col gap-6">
          {/* Caching Panel */}
          <div className={`rounded-2xl border shadow-sm p-6 ${
            isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
          }`}>
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <FiServer className="text-blue-500" />
              Redis Cache Controls
            </h2>
            <p className="text-sm opacity-70 mb-5 leading-relaxed">
              Answer caching skips LLM generation entirely for matching queries, lowering token cost and answering in under 5ms.
            </p>

            <div className={`p-4 rounded-xl border mb-5 text-sm ${
              isDark ? "bg-[#0b1b30] border-[#1e324a]" : "bg-gray-50 border-gray-200"
            }`}>
              <div className="flex justify-between mb-2">
                <span className="opacity-70">Total Saved Entries:</span>
                <span className="font-semibold">{cacheStats.cached_count}</span>
              </div>
              <div className="flex justify-between">
                <span className="opacity-70">Matching Threshold:</span>
                <span className="font-semibold text-blue-400">84% Similarity</span>
              </div>
            </div>

            <button 
              onClick={handleFlushCache}
              disabled={cacheStats.cached_count === 0}
              className={`w-full py-2.5 rounded-xl border text-sm font-semibold transition-all ${
                cacheStats.cached_count === 0
                  ? "opacity-50 cursor-not-allowed border-gray-600/30 text-gray-500"
                  : "border-red-500/40 text-red-500 hover:bg-red-500/10 hover:border-red-500"
              }`}
            >
              Clear Redis Cache
            </button>
          </div>

          {/* Dataset Compiler */}
          <div className={`rounded-2xl border shadow-sm p-6 ${
            isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
          }`}>
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <FiDownloadCloud className="text-purple-500" />
              Export Training Datasets
            </h2>
            <p className="text-sm opacity-70 mb-5 leading-relaxed">
              Compile approved feedback into SFT and DPO training files. Use these to trigger fine-tuning in Azure OpenAI once compute budget is approved.
            </p>

            <button 
              onClick={handleExport}
              className="w-full py-2.5 rounded-xl bg-purple-600 hover:bg-purple-700 text-white font-semibold text-sm transition-all"
            >
              Compile & Export
            </button>

            {exportStats && (
              <div className={`p-4 rounded-xl border mt-5 text-xs flex flex-col gap-2 ${
                isDark ? "bg-[#0b1b30] border-[#1e324a]" : "bg-gray-50 border-gray-200"
              }`}>
                <p className="font-semibold text-purple-400">Latest Export Stats:</p>
                <div className="flex justify-between">
                  <span>SFT Items:</span>
                  <span className="font-semibold">{exportStats.sft_count} records</span>
                </div>
                <div className="flex justify-between">
                  <span>DPO Items:</span>
                  <span className="font-semibold">{exportStats.dpo_count} records</span>
                </div>
                <p className="opacity-60 text-[10px] mt-1 break-all">Location: app/feedback/</p>
              </div>
            )}
          </div>
        </div>

      </div>
    </div>
  );
}

export default Dashboard;
