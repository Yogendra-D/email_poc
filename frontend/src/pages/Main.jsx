import React, { useEffect, useState } from "react";
import {
  FiCopy, FiEdit2, FiMic, FiRefreshCcw, FiThumbsUp, FiThumbsDown,
  FiImage, FiFileText, FiX, FiStar, FiCheckCircle, FiMessageSquare, FiPlusCircle,
} from "react-icons/fi";

import Markdown from "markdown-to-jsx";

import useEmailStore from "../store/useEmail.store";
import useAuthStore from "../store/useAuth.store";
import useFeedbackStore from "../store/useFeedback.store";

function Main({ theme }) {
  const isDark = theme === "dark";
  const [isDataSourceModalOpen, setIsDataSourceModalOpen] = useState(false);
  const [copySuccess, setCopySuccess] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [editedResponse, setEditedResponse] = useState("");
  const [showSaveModal, setShowSaveModal] = useState(false);
  const [showHistory, setShowHistory] = useState(false);

  // RLHF state
  const [rating, setRating] = useState(0);
  const [hoveredStar, setHoveredStar] = useState(0);
  const [feedbackAction, setFeedbackAction] = useState(null);
  const [manualFeedback, setManualFeedback] = useState("");
  const [selectedTags, setSelectedTags] = useState([]);

  const FEEDBACK_TAGS = [
    "Too generic", "Missing steps", "Wrong tone", "Too long",
    "Too short", "Needs more detail", "Incorrect information", "Add Hindi",
  ];

  const toggleTag = (tag) =>
    setSelectedTags((prev) => prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]);

  const {
    emailContent, setEmailContent, addFiles, removeFile, files,
    generateEmails, loading, emailResponse, error, resetAll, setEmailResponse,
    chatHistory, newConversation,
  } = useEmailStore();

  const { user } = useAuthStore();
  const { submitFeedback, submitting, submitted, error: feedbackError, lastResult } = useFeedbackStore();

  useEffect(() => {
    if (emailResponse?.output) {
      setEditedResponse(emailResponse.output);
      setRating(0);
      setFeedbackAction(null);
      setManualFeedback("");
      setSelectedTags([]);
    }
  }, [emailResponse]);

  const getTimeTaken = () => {
    if (emailResponse?.timestamps_data?.email_generation_start && emailResponse?.timestamps_data?.email_generation_end) {
      const start = new Date(emailResponse.timestamps_data.email_generation_start);
      const end = new Date(emailResponse.timestamps_data.email_generation_end);
      const diff = (end - start) / 1000;
      if (!isNaN(diff) && diff >= 0) {
        return `${diff.toFixed(1)} seconds`;
      }
    }
    return "—";
  };

  const handleCopy = async () => {
    const text = isEditing ? editedResponse : emailResponse?.output;
    if (text) {
      await navigator.clipboard.writeText(text);
      setCopySuccess(true);
      setTimeout(() => setCopySuccess(false), 2000);
    }
  };

  const handleApproveResponse = () => {
    const updated = { ...emailResponse, output: editedResponse };
    setEmailResponse(updated);
    setIsEditing(false);
    setShowSaveModal(true);
    setTimeout(() => setShowSaveModal(false), 2500);
    // Auto-submit edited feedback to the backend RLHF queue/system
    handleFeedback("edited");
  };

  const handleFeedback = async (action) => {
    if (!emailResponse) return;
    setFeedbackAction(action);
    await submitFeedback({
      question: emailResponse._original_email || emailContent || "Unknown query",
      bot_response: emailResponse.output || "",
      agent_response: action === "edited" ? editedResponse : emailResponse.output || "",
      action,
      rating: rating || 3,
      user_id: user?._id || "agent_user",
      manual_feedback: manualFeedback.trim() || null,
      tags: selectedTags,
    });
    setManualFeedback("");
    setSelectedTags([]);
  };
  
  const formatEmailResponse = (text = "") => {
  return text
    .replace(/```(?:markdown)?/gi, "")
    .replace(/\r\n/g, "\n")
    .replace(/[ \t]+$/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/([^\n])\n(?=\d+\.\s+)/g, "$1\n\n")
    .replace(/([^\n])\n(?=-\s+)/g, "$1\n\n")
    .replace(/(Dear Customer,)\s*/i, "$1\n\n")
    .replace(/(Thanks,)\s*/i, "$1\n")
    .replace(/(Team Mirae Asset)\s*$/i, "$1")
    .trim();
  };

  const imageFile = files.find((f) => f.type.startsWith("image/"));
  const pdfFile   = files.find((f) => f.type === "application/pdf");
  const audioFile = files.find((f) => f.type.startsWith("audio/"));

  const renderContextItems = () => {
    if (!emailResponse?.context?.length)
      return <p className="text-gray-500">No context data available.</p>;
    return emailResponse.context.map((ctx, idx) => (
      <div key={idx} className={`p-3 rounded-lg mb-3 ${
        isDark ? "bg-[#0a1a2f] border border-[#1e2f44]" : "bg-gray-50 border border-gray-200"
      }`}>
        <pre className="whitespace-pre-wrap font-sans text-sm">{ctx.text}</pre>
      </div>
    ));
  };

  return (
    <div className={`w-full min-h-screen px-6 py-5 transition-all duration-300 ${isDark ? "bg-[#020817]" : "bg-[#eef3f9]"}`}>

      {/* ========================= EMAIL SECTION ========================= */}
      <div className={`w-full rounded-2xl border shadow-sm p-5 transition-all duration-300 ${
        isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
      }`}>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <h2 className={`text-[32px] font-medium ${isDark ? "text-white" : "text-[#1f2937]"}`}>
              Enter your E-mail
            </h2>
            {chatHistory.length > 0 && (
              <span className={`text-xs px-2 py-1 rounded-full font-medium ${
                isDark ? "bg-blue-900/50 text-blue-300" : "bg-blue-100 text-blue-600"
              }`}>
                <FiMessageSquare size={11} className="inline mr-1" />
                {chatHistory.length} message{chatHistory.length > 1 ? "s" : ""} in session
              </span>
            )}
          </div>
          <div className="flex items-center gap-3">
            {chatHistory.length > 0 && (
              <button
                onClick={() => newConversation(user?._id || "agent_user")}
                className={`flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg border transition-all ${
                  isDark ? "border-red-700 text-red-400 hover:bg-red-900/20" : "border-red-300 text-red-500 hover:bg-red-50"
                }`}>
                <FiPlusCircle size={13} />
                New Conversation
              </button>
            )}
            <button onClick={() => setIsDataSourceModalOpen(true)}
              className={`text-sm font-medium cursor-pointer hover:underline focus:outline-none ${
                isDark ? "text-gray-300 hover:text-blue-400" : "text-gray-600 hover:text-blue-600"
              }`}>
              Data Source
            </button>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-red-100 border border-red-300 text-red-700 text-sm">
            ⚠️ {error}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div>
            <textarea placeholder="Enter or paste the email" value={emailContent}
              onChange={(e) => setEmailContent(e.target.value)}
              className={`w-full h-50 resize-none rounded-xl border p-4 outline-none text-sm transition-all ${
                isDark
                  ? "bg-[#13253d] border-[#233b5b] text-white placeholder:text-gray-500"
                  : "bg-[#f8fafc] border-[#d7dee7] text-gray-700 placeholder:text-gray-400"
              }`}
            />
          </div>

          <div className="flex flex-col justify-between">
            <div className="space-y-4">
              <UploadItem icon={<FiImage />} title="Upload Image" isDark={isDark} file={imageFile}
                accept="image/*" subtitle="PNG, JPG, JPEG • Max 5MB"
                maxBytes={5 * 1024 * 1024}
                onRemove={() => removeFile(files.findIndex((f) => f.type.startsWith("image/")))}
                onFileChange={(e) => addFiles(e.target.files[0], 5 * 1024 * 1024)}
              />
              <UploadItem icon={<FiFileText />} title="Upload PDF" isDark={isDark} accept=".pdf,application/pdf"
                subtitle="PDF files only • Max 10MB" file={pdfFile}
                maxBytes={10 * 1024 * 1024}
                onRemove={() => removeFile(files.findIndex((f) => f.type === "application/pdf"))}
                onFileChange={(e) => addFiles(e.target.files[0], 10 * 1024 * 1024)}
              />
              <UploadItem icon={<FiMic />} title="Upload Voice" isDark={isDark} accept="audio/*"
                subtitle="MP3, WAV • Max 15MB" file={audioFile}
                maxBytes={15 * 1024 * 1024}
                onRemove={() => removeFile(files.findIndex((f) => f.type.startsWith("audio/")))}
                onFileChange={(e) => addFiles(e.target.files[0], 15 * 1024 * 1024)}
              />
            </div>

            <div className="grid grid-cols-2 gap-y-3 mt-6 text-sm">
              <StatItem label="Multi-Intent identification:" value={emailResponse?.multi_intent || "—"} isDark={isDark} />
              <StatItem label="Sentiment Analysis:" value={emailResponse?.sentiment_analysis || "—"} isDark={isDark} />
              <StatItem label="Multi-lingual:" value={emailResponse?.multi_lingual || "—"} isDark={isDark} />
              <StatItem label="Query Category:" value={emailResponse?.detected_category || "—"} isDark={isDark} />
              <StatItem label="Time Taken:" value={getTimeTaken()} isDark={isDark} />
            </div>
          </div>
        </div>

        <div className="flex items-center justify-center gap-4 mt-6">
          <button onClick={resetAll} disabled={loading}
            className={`flex items-center gap-2 px-5 py-2 rounded-lg text-sm border transition-all ${
              isDark ? "border-[#2b4566] bg-[#13253d] text-white hover:bg-[#1b3554]"
                     : "border-[#d5dde7] bg-white text-gray-700 hover:bg-gray-100"
            }`}>
            <FiRefreshCcw size={15} /> Reset
          </button>

          <button onClick={() => generateEmails(user?._id)} disabled={loading}
            className={`px-6 py-2 rounded-lg text-white text-sm font-medium transition-all ${
              loading ? "bg-blue-400 cursor-not-allowed" : "bg-blue-600 hover:bg-blue-700"
            }`}>
            {loading ? "Generating ↑" : "Generate ↑"}
          </button>
        </div>
      </div>

      {/* ========================= CONVERSATION HISTORY PILL ========================= */}
      {chatHistory.length > 1 && (
        <div className="flex justify-end mt-4">
          <button
            onClick={() => setShowHistory(true)}
            className={`flex items-center gap-2 px-4 py-2 rounded-full text-xs font-medium shadow-sm border transition-all ${
              isDark
                ? "bg-[#0a1a2f] border-[#1e2f44] text-blue-300 hover:bg-[#1a2f4f]"
                : "bg-white border-blue-200 text-blue-600 hover:bg-blue-50"
            }`}
          >
            <FiMessageSquare size={13} />
            {chatHistory.length} exchanges in session
          </button>
        </div>
      )}

      {/* ========================= HISTORY DRAWER ========================= */}
      {showHistory && (
        <div className="fixed inset-0 z-50 flex justify-end">
          {/* Backdrop */}
          <div
            className="absolute inset-0 bg-black/40 backdrop-blur-sm"
            onClick={() => setShowHistory(false)}
          />
          {/* Drawer */}
          <div className={`relative w-full max-w-md h-full flex flex-col shadow-2xl z-10 ${
            isDark ? "bg-[#041222] border-l border-[#10243d]" : "bg-white border-l border-gray-200"
          }`}>
            {/* Header */}
            <div className={`flex items-center justify-between px-5 py-4 border-b ${
              isDark ? "border-[#10243d]" : "border-gray-200"
            }`}>
              <div className="flex items-center gap-2">
                <FiMessageSquare className={isDark ? "text-blue-400" : "text-blue-500"} size={16} />
                <h3 className={`font-semibold text-sm ${isDark ? "text-white" : "text-gray-800"}`}>
                  Conversation History
                </h3>
                <span className={`text-xs px-2 py-0.5 rounded-full ${
                  isDark ? "bg-[#1a3550] text-blue-300" : "bg-blue-100 text-blue-600"
                }`}>
                  {chatHistory.length} exchanges
                </span>
              </div>
              <button onClick={() => setShowHistory(false)}
                className={`p-1.5 rounded-full transition-colors ${
                  isDark ? "text-gray-400 hover:text-white hover:bg-gray-700" : "text-gray-500 hover:bg-gray-100"
                }`}>
                <FiX size={18} />
              </button>
            </div>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
              {chatHistory.map((exchange, idx) => (
                <div key={idx} className={`rounded-xl p-4 border ${
                  isDark ? "bg-[#0a1a2f] border-[#1e2f44]" : "bg-gray-50 border-gray-200"
                }`}>
                  <div className="flex items-start gap-2 mb-2">
                    <span className={`text-xs font-semibold px-2 py-0.5 rounded shrink-0 ${
                      isDark ? "bg-blue-900 text-blue-300" : "bg-blue-100 text-blue-600"
                    }`}>You</span>
                    <p className={`text-sm ${isDark ? "text-gray-300" : "text-gray-700"}`}>
                      {exchange.question}
                    </p>
                  </div>
                  <div className="flex items-start gap-2">
                    <span className={`text-xs font-semibold px-2 py-0.5 rounded shrink-0 ${
                      isDark ? "bg-green-900 text-green-300" : "bg-green-100 text-green-600"
                    }`}>AI</span>
                    <p className={`text-xs ${isDark ? "text-gray-400" : "text-gray-500"}`}>
                      {exchange.answer?.replace(/[#*`]/g, "").slice(0, 200)}...
                    </p>
                  </div>
                  <p className={`text-xs mt-2 text-right ${isDark ? "text-gray-600" : "text-gray-400"}`}>
                    {exchange.timestamp}
                  </p>
                </div>
              ))}
            </div>

            {/* Footer */}
            <div className={`px-4 py-3 border-t ${isDark ? "border-[#10243d]" : "border-gray-200"}`}>
              <button
                onClick={() => { newConversation(user?._id || "agent_user"); setShowHistory(false); }}
                className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium border transition-all border-red-400 text-red-400 hover:bg-red-50"
              >
                <FiPlusCircle size={14} />
                New Conversation
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ========================= AI RESPONSE ========================= */}
      <div className={`mt-7 w-full rounded-2xl border shadow-sm p-5 transition-all duration-300 ${
        isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
      }`}>
        <div className="flex items-center justify-between mb-5">
          <h2 className={`text-[30px] font-medium ${isDark ? "text-white" : "text-[#1f2937]"}`}>
            AI Response
          </h2>
          <div className="flex items-center gap-5">
            <button onClick={() => setIsEditing(!isEditing)}
              className={`flex items-center gap-2 text-sm transition-all cursor-pointer opacity-70 hover:text-gray-700 ${
                isDark ? "text-gray-300" : "text-gray-900"
              }`}>
              <FiEdit2 size={15} />
              {isEditing ? "Cancel Edit" : "Didn't like response?"}
            </button>
            <button onClick={handleCopy}
              className={`flex items-center gap-2 text-sm transition-all ${
                isDark ? "text-gray-300 hover:text-blue-400" : "text-gray-600 hover:text-blue-600"
              }`}>
              <FiCopy size={15} />
              {copySuccess ? "Copied!" : "Copy"}
            </button>
          </div>
        </div>

        <div className={`min-h-70 rounded-xl border p-6 text-sm transition-all ${
          isDark ? "bg-[#13253d] border-[#233b5b] text-gray-200" : "bg-[#f8fafc] border-[#d7dee7] text-gray-700"
        }`}>
          {isEditing ? (
            <textarea value={editedResponse} onChange={(e) => setEditedResponse(e.target.value)}
              className={`w-full min-h-70 bg-transparent border-none resize-none focus:outline-none leading-7 ${
                isDark ? "text-gray-200" : "text-gray-700"
              }`}
            />
          ) : (
            <div className={`email-response leading-7 ${isDark ? "text-gray-200" : "text-gray-800"}`}>
              <Markdown options={{
                overrides: {
                  p:      { props: { style: { marginBottom: "12px", lineHeight: "1.75" } } },
                  strong: { props: { style: { fontWeight: "600", color: isDark ? "#ffffff" : "#000000" } } },
                  ul:     { props: { style: { marginBottom: "12px", paddingLeft: "20px" } } },
                  ol:     { props: { style: { marginBottom: "12px", paddingLeft: "20px" } } },
                  li:     { props: { style: { marginBottom: "6px", lineHeight: "1.7" } } },
                  h1:     { props: { style: { fontSize: "16px", fontWeight: "600", marginBottom: "10px" } } },
                  h2:     { props: { style: { fontSize: "15px", fontWeight: "600", marginBottom: "8px" } } },
                },
              }}>
                {formatEmailResponse(emailResponse?.output || "Generated summary will appear here...")}
              </Markdown>
            </div>
          )}
        </div>

        {isEditing && (
          <div className="flex justify-end mt-4">
            <button onClick={handleApproveResponse}
              className={`flex items-center gap-2 px-5 py-2 rounded-lg border text-sm transition-all ${
                isDark ? "border-[#2b4566] bg-[#13253d] text-white hover:bg-[#1b3554]"
                       : "border-[#d5dde7] bg-white text-gray-700 hover:bg-gray-100"
              }`}>
              <FiThumbsUp size={15} />
              Save Edit
            </button>
          </div>
        )}

        {/* Deep Link — relevant app page */}
        {emailResponse?.deep_link && (
          <div className={`mt-5 flex items-center gap-3 p-4 rounded-xl border ${
            isDark ? "bg-[#051628] border-[#1a3550]" : "bg-blue-50 border-blue-200"
          }`}>
            <div className="flex-1">
              <p className={`text-xs font-semibold uppercase tracking-wide mb-0.5 ${
                isDark ? "text-blue-400" : "text-blue-500"
              }`}>
                Resolve faster — go directly to
              </p>
              <p className={`text-sm font-medium ${isDark ? "text-white" : "text-gray-800"}`}>
                {emailResponse.deep_link.page}
              </p>
              <p className={`text-xs mt-0.5 ${isDark ? "text-gray-400" : "text-gray-500"}`}>
                {emailResponse.deep_link.description}
              </p>
            </div>
            <a
              href={emailResponse.deep_link.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium transition-all whitespace-nowrap"
            >
              Open in App →
            </a>
          </div>
        )}
      </div>

      {/* ========================= RLHF FEEDBACK SECTION ========================= */}
      {emailResponse?.output && (
        <div className={`mt-7 w-full rounded-2xl border shadow-sm p-5 transition-all duration-300 ${
          isDark ? "bg-[#041222] border-[#10243d]" : "bg-white border-[#d9e2ec]"
        }`}>
          <h2 className={`text-[24px] font-medium mb-1 ${isDark ? "text-white" : "text-[#1f2937]"}`}>
            Feedback
          </h2>
          <p className={`text-sm mb-5 ${isDark ? "text-gray-400" : "text-gray-500"}`}>
            Review the AI response and submit feedback. Approved or edited responses are automatically injected into the knowledge base so the AI learns from them.
          </p>

          {/* Star Rating */}
          <div className="flex items-center gap-2 mb-5">
            <span className={`text-sm font-medium ${isDark ? "text-gray-300" : "text-gray-600"}`}>
              Rate this response:
            </span>
            <div className="flex gap-1">
              {[1, 2, 3, 4, 5].map((star) => (
                <button key={star} onClick={() => setRating(star)}
                  onMouseEnter={() => setHoveredStar(star)}
                  onMouseLeave={() => setHoveredStar(0)}
                  className="text-2xl transition-all">
                  <FiStar
                    size={22}
                    className={star <= (hoveredStar || rating) ? "text-yellow-400" : isDark ? "text-gray-600" : "text-gray-300"}
                    style={{ fill: star <= (hoveredStar || rating) ? "#facc15" : "none" }}
                  />
                </button>
              ))}
            </div>
            {rating > 0 && (
              <span className={`text-sm ${isDark ? "text-gray-400" : "text-gray-500"}`}>
                {["", "Poor", "Fair", "Good", "Very Good", "Excellent"][rating]}
              </span>
            )}
          </div>

          {/* Quick-pick tags */}
          <div className="mb-4">
            <p className={`text-xs font-medium mb-2 ${isDark ? "text-gray-400" : "text-gray-500"}`}>
              What could be improved? (optional)
            </p>
            <div className="flex flex-wrap gap-2">
              {FEEDBACK_TAGS.map((tag) => (
                <button key={tag} onClick={() => toggleTag(tag)}
                  className={`px-3 py-1 rounded-full text-xs font-medium border transition-all ${
                    selectedTags.includes(tag)
                      ? "bg-blue-600 border-blue-600 text-white"
                      : isDark
                        ? "border-[#1e2f44] text-gray-400 hover:border-blue-500 hover:text-blue-400"
                        : "border-gray-300 text-gray-500 hover:border-blue-400 hover:text-blue-600"
                  }`}>
                  {tag}
                </button>
              ))}
            </div>
          </div>

          {/* Manual feedback textarea */}
          <div className="mb-5">
            <p className={`text-xs font-medium mb-2 ${isDark ? "text-gray-400" : "text-gray-500"}`}>
              Describe what was missing or how to improve this response:
            </p>
            <textarea
              value={manualFeedback}
              onChange={(e) => setManualFeedback(e.target.value)}
              placeholder="e.g. The steps for KYC update were missing. Please include document upload instructions next time."
              rows={3}
              className={`w-full rounded-xl px-4 py-3 text-sm border resize-none transition-all outline-none focus:ring-2 ${
                isDark
                  ? "bg-[#0a1a2f] border-[#1e2f44] text-gray-200 placeholder-gray-600 focus:ring-blue-800"
                  : "bg-gray-50 border-gray-200 text-gray-700 placeholder-gray-400 focus:ring-blue-200"
              }`}
            />
            {manualFeedback.trim() && (
              <p className={`text-xs mt-1 ${isDark ? "text-blue-400" : "text-blue-500"}`}>
                ✓ Your note will be saved and used to personalise future responses for you.
              </p>
            )}
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap gap-3">
            <button onClick={() => handleFeedback("approved")}
              disabled={submitting || submitted}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-medium bg-green-600 hover:bg-green-700 text-white transition-all disabled:opacity-60 disabled:cursor-not-allowed">
              <FiThumbsUp size={15} />
              {submitting && feedbackAction === "approved" ? "Submitting..." : "Approve"}
            </button>

            <button onClick={() => setIsEditing(true)} disabled={submitting}
              className={`flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-medium border transition-all disabled:opacity-60 ${
                isDark ? "border-yellow-600 text-yellow-400 hover:bg-yellow-900/30"
                       : "border-yellow-500 text-yellow-600 hover:bg-yellow-50"
              }`}>
              <FiEdit2 size={15} />
              Edit &amp; Approve
            </button>

            {isEditing && (
              <button onClick={() => handleFeedback("edited")}
                disabled={submitting || submitted}
                className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-medium bg-yellow-500 hover:bg-yellow-600 text-white transition-all disabled:opacity-60">
                <FiCheckCircle size={15} />
                {submitting && feedbackAction === "edited" ? "Submitting..." : "Submit Edited"}
              </button>
            )}

            <button onClick={() => handleFeedback("rejected")}
              disabled={submitting || submitted}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-medium bg-red-600 hover:bg-red-700 text-white transition-all disabled:opacity-60">
              <FiThumbsDown size={15} />
              {submitting && feedbackAction === "rejected" ? "Submitting..." : "Reject"}
            </button>
          </div>

          {submitted && lastResult && (
            <div className={`mt-4 p-3 rounded-xl text-sm flex items-start gap-2 ${
              lastResult.injected_into_milvus
                ? "bg-green-100 border border-green-300 text-green-700"
                : "bg-blue-50 border border-blue-200 text-blue-700"
            }`}>
              <FiCheckCircle className="mt-0.5 shrink-0" />
              <div>
                <span className="font-medium">Feedback saved!</span>
                <span className="ml-1">{lastResult.injection_reason || (lastResult.injected_into_milvus ? "AI has learned from this response." : "Saved to your personal profile.")}</span>
              </div>
            </div>
          )}
          {feedbackError && (
            <div className="mt-4 p-3 rounded-xl bg-red-100 border border-red-300 text-red-700 text-sm">
              ⚠️ {feedbackError}
            </div>
          )}
        </div>
      )}

      {/* ========================= DATA SOURCE MODAL ========================= */}
      {isDataSourceModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black bg-opacity-50 backdrop-blur-sm">
          <div className={`relative w-full max-w-3xl max-h-[80vh] rounded-2xl shadow-xl flex flex-col ${
            isDark ? "bg-[#041222] border border-[#1e2f44]" : "bg-white border border-gray-200"
          }`}>
            <div className="flex justify-between items-center p-5 border-b border-gray-200">
              <h3 className={`text-xl font-semibold ${isDark ? "text-white" : "text-gray-800"}`}>Context Data</h3>
              <button onClick={() => setIsDataSourceModalOpen(false)}
                className={`p-1 rounded-full transition-colors ${
                  isDark ? "text-gray-400 hover:text-white hover:bg-gray-700"
                         : "text-gray-500 hover:text-gray-900 hover:bg-gray-100"
                }`}>
                <FiX size={20} />
              </button>
            </div>
            <div className="p-5 overflow-y-auto flex-1">{renderContextItems()}</div>
            <div className="p-4 border-t border-gray-200 flex justify-end">
              <button onClick={() => setIsDataSourceModalOpen(false)}
                className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                  isDark ? "bg-gray-700 hover:bg-gray-600 text-white" : "bg-gray-200 hover:bg-gray-300 text-gray-800"
                }`}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ================= SAVE SUCCESS MODAL ================= */}
      {showSaveModal && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/40 backdrop-blur-sm">
          <div className={`w-[350px] rounded-2xl p-6 shadow-2xl text-center ${
            isDark ? "bg-[#041222] border border-[#1e2f44]" : "bg-white border border-gray-200"
          }`}>
            <div className="flex justify-center mb-4">
              <div className="w-20 h-20 rounded-full bg-green-100 flex items-center justify-center animate-bounce">
                <svg className="w-10 h-10 text-green-600" fill="none" stroke="currentColor" strokeWidth="3" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                </svg>
              </div>
            </div>
            <h2 className={`text-xl font-semibold mb-2 ${isDark ? "text-white" : "text-gray-800"}`}>
              Response Saved Successfully
            </h2>
            <p className={`text-sm ${isDark ? "text-gray-400" : "text-gray-500"}`}>
              Your edited response is now saved.
            </p>
            <button onClick={handleCopy}
              className="mt-5 px-5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm">
              {copySuccess ? "Copied!" : "Copy Response"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function UploadItem({ icon, title, isDark, onFileChange, accept, file, onRemove, subtitle, maxBytes }) {
  const [sizeError, setSizeError] = useState("");

  const handleChange = (e) => {
    const selected = e.target.files[0];
    if (!selected) return;
    if (maxBytes && selected.size > maxBytes) {
      setSizeError(`File too large. Max ${Math.round(maxBytes / (1024 * 1024))}MB allowed.`);
      e.target.value = "";
      return;
    }
    setSizeError("");
    onFileChange(e);
  };

  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-4">
        <div>
          <div className="flex items-center gap-3 w-40">
            <div className={`text-lg ${isDark ? "text-gray-300" : "text-gray-600"}`}>{icon}</div>
            <p className={`text-sm ${isDark ? "text-gray-200" : "text-gray-700"}`}>{title}</p>
          </div>
          <p className={`text-xs mt-0.5 ml-1.5 ${isDark ? "text-gray-400" : "text-gray-500"}`}>{subtitle}</p>
        </div>
        <div className="flex-1">
          {file && (
            <div className={`flex items-center justify-between px-3 py-2 rounded-lg text-sm ${
              isDark ? "bg-[#13253d] text-gray-200" : "bg-gray-100 text-gray-700"
            }`}>
              <span className="truncate">{file.name}</span>
              <button onClick={() => { setSizeError(""); onRemove(); }} className="text-red-500"><FiX size={16} /></button>
            </div>
          )}
        </div>
        <label className={`cursor-pointer px-4 py-1.5 rounded-lg border text-xs whitespace-nowrap transition-all ${
          isDark ? "bg-[#13253d] border-[#2b4566] text-gray-200 hover:bg-[#1b3554]"
                 : "bg-white border-[#d5dde7] text-gray-700 hover:bg-gray-100"
        }`}>
          Choose File
          <input type="file" className="hidden" accept={accept} onChange={handleChange} />
        </label>
      </div>
      {sizeError && <p className="text-xs text-red-500 ml-1">{sizeError}</p>}
    </div>
  );
}

function StatItem({ label, value, isDark }) {
  return (
    <p className={`text-sm ${isDark ? "text-gray-300" : "text-gray-600"}`}>
      {label}
      <span className={`font-semibold ${isDark ? "text-white" : "text-black"}`}> {value}</span>
    </p>
  );
}

export default Main;
