// import React, { useState } from "react";
// import { RxAvatar } from "react-icons/rx";
// import {
//   FiChevronDown,
//   FiMoon,
//   FiSun,
//   FiX,
//   FiDollarSign,
// } from "react-icons/fi";

// import aiHorizon from "../assets/aiHorizon.png";

// import useAuthStore from "../store/useAuth.store";
// import useEmailStore from "../store/useEmail.store";

// function Navbar({ theme, toggleTheme, user }) {
//   const { logout } = useAuthStore();
//   const { emailResponse } = useEmailStore();

//   const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
//   const [isCostModalOpen, setIsCostModalOpen] = useState(false);

//   const isDark = theme === "dark";

//   const costData = emailResponse?.cost_analysis || [];

//   return (
//     <nav
//       className={`
//         w-full
//         h-20
//         px-8
//         flex
//         items-center
//         justify-between
//         relative
//         transition-all
//         duration-300

//         ${isDark ? "bg-[#020817]" : "bg-[#eef3f9]"}
//       `}
//     >
//       {/* ================= LEFT LOGO ================= */}
//       <div className="flex items-center">
//         <img
//           src={aiHorizon}
//           alt="AI Horizon"
//           className="w-28 h-20 object-contain"
//         />
//       </div>

//       {/* ================= TITLE ================= */}
//       <div className="absolute left-1/2 -translate-x-1/2">
//         <h2
//           className={`
//             text-3xl
//             tracking-wide
//             font-medium
//             transition-all
//             duration-300

//             ${isDark ? "text-white" : "text-[#1f2937]"}
//           `}
//         >
//           Smart Email Analyzer
//         </h2>
//       </div>

//       {/* ================= USER SECTION ================= */}
//       <div className="relative">
//         <div
//           onClick={() => setIsUserMenuOpen(!isUserMenuOpen)}
//           className={`
//             flex
//             items-center
//             gap-3
//             cursor-pointer
//             px-4
//             py-2
//             rounded-2xl
//             transition-all
//             duration-300

//             ${isDark ? "hover:bg-[#13253d]" : "hover:bg-white"}
//           `}
//         >
//           {/* Avatar */}
//           <div
//             className={`
//               p-2
//               rounded-full
//               transition-all

//               ${isDark ? "bg-[#13253d]" : "bg-white"}
//             `}
//           >
//             <RxAvatar
//               size={26}
//               className={isDark ? "text-white" : "text-gray-700"}
//             />
//           </div>

//           {/* User Info */}
//           <div className="flex flex-col text-left">
//             <p
//               className={`
//                 text-sm
//                 font-semibold

//                 ${isDark ? "text-white" : "text-gray-800"}
//               `}
//             >
//               {user?.name || ""}
//             </p>
//             <p
//               className={`
//                 text-xs

//                 ${isDark ? "text-gray-400" : "text-gray-500"}
//               `}
//             >
//               {user?.email || ""}
//             </p>
//           </div>

//           {/* Dropdown Icon */}
//           <FiChevronDown
//             className={`
//               transition-all
//               duration-300

//               ${isDark ? "text-gray-300" : "text-gray-600"}

//               ${isUserMenuOpen ? "rotate-180" : ""}
//             `}
//           />
//         </div>

//         {/* ================= DROPDOWN ================= */}
//         {isUserMenuOpen && (
//           <div
//             className={`
//               absolute
//               right-0
//               mt-3
//               w-60
//               rounded-2xl
//               shadow-2xl
//               overflow-hidden
//               z-50
//               transition-all
//               duration-300

//               ${isDark ? "bg-[#0f172a]" : "bg-white"}
//             `}
//           >
//             {/* THEME TOGGLE */}
//             <div
//               className={`
//                 flex
//                 items-center
//                 justify-between
//                 px-5
//                 py-4
//                 cursor-pointer
//                 transition-all
//                 duration-300

//                 ${isDark ? "hover:bg-[#13253d]" : "hover:bg-gray-100"}
//               `}
//             >
//               {/* Left */}
//               <div className="flex items-center gap-3">
//                 {theme === "light" ? (
//                   <FiSun className="text-yellow-500" size={18} />
//                 ) : (
//                   <FiMoon className="text-blue-400" size={18} />
//                 )}
//                 <span
//                   className={`
//                     text-sm
//                     font-medium

//                     ${isDark ? "text-white" : "text-black"}
//                   `}
//                 >
//                   {theme === "light" ? "Light Theme" : "Dark Theme"}
//                 </span>
//               </div>

//               {/* Toggle */}
//               <button
//                 onClick={toggleTheme}
//                 className={`
//                   w-12
//                   h-6
//                   flex
//                   items-center
//                   rounded-full
//                   p-1
//                   transition-all
//                   duration-300

//                   ${theme === "dark" ? "bg-blue-500 justify-end" : "bg-gray-300 justify-start"}
//                 `}
//               >
//                 <div className="w-4 h-4 bg-white rounded-full" />
//               </button>
//             </div>

//             {/* COST ANALYSIS BUTTON – opens modal & closes dropdown */}
//             <div>
//               <button
//                 onClick={() => {
//                   setIsCostModalOpen(true);
//                   setIsUserMenuOpen(false);
//                 }}
//                 className={`
//                   w-full
//                   text-left
//                   px-5
//                   py-3
//                   text-sm
//                   cursor-pointer
//                   transition-all
//                   duration-300
//                   flex items-center gap-2

//                   ${isDark ? "text-white hover:bg-[#13253d]" : "text-gray-800 hover:bg-gray-100"}
//                 `}
//               >
//                 <FiDollarSign size={16} />
//                 Cost Analysis
//               </button>
//             </div>

//             {/* LOGOUT */}
//             <div
//               className={`
//                 px-5
//                 py-3
//                 text-sm
//                 cursor-pointer
//                 transition-all
//                 duration-300

//                 ${isDark ? "hover:bg-red-900/20" : "hover:bg-red-50"}
//                 text-red-500
//               `}
//               onClick={() => logout()}
//             >
//               Logout
//             </div>
//           </div>
//         )}
//       </div>

//       {/* ================= COST ANALYSIS MODAL ================= */}

//       {isCostModalOpen && (
//         <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black bg-opacity-50 backdrop-blur-sm">
//           <div
//             className={`
//               relative
//               w-full
//               max-w-2xl
//               max-h-[80vh]
//               rounded-2xl
//               shadow-xl
//               flex
//               flex-col
//               ${isDark ? "bg-[#041222] border border-[#1e2f44]" : "bg-white border border-gray-200"}
//             `}
//           >
//             {/* Modal Header */}
//             <div className="flex justify-between items-center p-5 border-b border-gray-200 dark:border-gray-700">
//               <h3
//                 className={`text-xl font-semibold flex items-center gap-2 ${
//                   isDark ? "text-white" : "text-gray-800"
//                 }`}
//               >
//                 <FiDollarSign className="text-yellow-500" />
//                 Cost Analysis
//               </h3>
//               <button
//                 onClick={() => setIsCostModalOpen(false)}
//                 className={`p-1 rounded-full transition-colors ${
//                   isDark
//                     ? "text-gray-400 hover:text-white hover:bg-gray-700"
//                     : "text-gray-500 hover:text-gray-900 hover:bg-gray-100"
//                 }`}
//               >
//                 <FiX size={20} />
//               </button>
//             </div>

//             {/* Modal Body */}
//             <div className="p-5 overflow-y-auto flex-1">
//               {costData.length === 0 ? (
//                 <p className={`text-sm ${isDark ? "text-gray-400" : "text-gray-500"}`}>
//                   No cost analysis data available. Generate an email response first.
//                 </p>
//               ) : (
//                 <div className="space-y-4">
//                   {costData.map((item, idx) => (
//                     <div
//                       key={idx}
//                       className={`p-4 rounded-xl border ${
//                         isDark
//                           ? "bg-[#13253d] border-[#233b5b] text-gray-200"
//                           : "bg-gray-50 border-gray-200 text-gray-700"
//                       }`}
//                     >
//                       {/* Adjust these fields based on actual data structure */}
//                       <div className="flex justify-between mb-1">
//                         <span className="font-medium">{item.service || "Service"}</span>
//                         <span className="font-semibold">{item.cost || "—"}</span>
//                       </div>
//                       {item.details && (
//                         <p className="text-xs mt-1 opacity-80">{item.details}</p>
//                       )}
//                       {item.tokens && (
//                         <p className="text-xs mt-1 opacity-80">Tokens: {item.tokens}</p>
//                       )}
//                       {/* Fallback: show raw item if structure unknown */}
//                       {!item.service && !item.cost && (
//                         <pre className="text-xs whitespace-pre-wrap">
//                           {JSON.stringify(item, null, 2)}
//                         </pre>
//                       )}
//                     </div>
//                   ))}
//                 </div>
//               )}
//             </div>

//             {/* Modal Footer */}
//             <div className="p-4 border-t border-gray-200 dark:border-gray-700 flex justify-end">
//               <button
//                 onClick={() => setIsCostModalOpen(false)}
//                 className={`
//                   px-4 py-2 rounded-lg text-sm font-medium transition-all
//                   ${isDark ? "bg-gray-700 hover:bg-gray-600 text-white" : "bg-gray-200 hover:bg-gray-300 text-gray-800"}
//                 `}
//               >
//                 Close
//               </button>
//             </div>
//           </div>
//         </div>
//       )}
      
//     </nav>
//   );
// }

// export default Navbar;


import React, { useState, useEffect } from "react";
import { RxAvatar } from "react-icons/rx";
import {
  FiChevronDown,
  FiMoon,
  FiSun,
  FiX,
  FiDollarSign,
  FiChevronRight,
} from "react-icons/fi";

import aiHorizon from "../assets/aiHorizon.png";
import useAuthStore from "../store/useAuth.store";
// useEmailStore is no longer needed for cost analysis, but keep if used elsewhere
// import useEmailStore from "../store/useEmail.store";

import axiosInstance from "../services/api"; // make sure axios is installed

function Navbar({ theme, toggleTheme, user, currentView, onNavigate }) {
  const { logout } = useAuthStore();

  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const [isCostModalOpen, setIsCostModalOpen] = useState(false);

  // New state for cost analysis data
  const [costData, setCostData] = useState([]);
  const [loadingCost, setLoadingCost] = useState(false);
  const [errorCost, setErrorCost] = useState(null);

  const isDark = theme === "dark";

  // -------------- Fetch cost analysis --------------
  const fetchCostAnalysis = async () => {
    setLoadingCost(true);
    setErrorCost(null);
    try {
      // Replace with your actual backend URL if different
      const { data } = await axiosInstance.get("/email/email-cost-analysis", {
        params: { page: 1, limit: 10 }, // adjust as needed
      });
      setCostData(data.data);
    } catch (err) {
      setErrorCost(err.response?.data?.message || "Failed to load cost data.");
    } finally {
      setLoadingCost(false);
    }
  };

  // Fetch when modal opens
  useEffect(() => {
    if (isCostModalOpen) {
      fetchCostAnalysis();
    }
  }, [isCostModalOpen]);

  // Optional: expandable row state
  const [expandedRows, setExpandedRows] = useState({});

  const toggleExpand = (id) => {
    setExpandedRows((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  // --------------- Render ---------------
  return (
    <nav
      className={`
        w-full h-20 px-8 flex items-center justify-between relative transition-all duration-300
        ${isDark ? "bg-[#020817]" : "bg-[#eef3f9]"}
      `}
    >
      {/* ================= LEFT LOGO & TABS ================= */}
      <div className="flex items-center gap-6">
        <img
          src={aiHorizon}
          alt="AI Horizon"
          className="w-28 h-20 object-contain"
        />

        <div className="flex items-center gap-2">
          <button
            onClick={() => onNavigate("analyzer")}
            className={`px-4 py-2 text-sm font-semibold rounded-xl transition-all duration-300 ${
              currentView === "analyzer"
                ? isDark ? "bg-[#13253d] text-white border border-[#2b4566]" : "bg-white text-[#1f2937] shadow-sm border border-gray-200"
                : isDark ? "text-gray-400 hover:text-white" : "text-gray-500 hover:text-[#1f2937]"
            }`}
          >
            Email Analyzer
          </button>
          <button
            onClick={() => onNavigate("admin")}
            className={`px-4 py-2 text-sm font-semibold rounded-xl transition-all duration-300 ${
              currentView === "admin"
                ? isDark ? "bg-[#13253d] text-white border border-[#2b4566]" : "bg-white text-[#1f2937] shadow-sm border border-gray-200"
                : isDark ? "text-gray-400 hover:text-white" : "text-gray-500 hover:text-[#1f2937]"
            }`}
          >
            Admin Dashboard
          </button>
        </div>
      </div>

      {/* ================= TITLE ================= */}
      <div className="absolute left-1/2 -translate-x-1/2 hidden md:block">
        <h2
          className={`text-2xl tracking-wide font-medium transition-all duration-300 ${
            isDark ? "text-white" : "text-[#1f2937]"
          }`}
        >
          Smart Email Analyzer
        </h2>
      </div>

      {/* ================= USER SECTION ================= */}
      <div className="relative">
        <div
          onClick={() => setIsUserMenuOpen(!isUserMenuOpen)}
          className={`
            flex items-center gap-3 cursor-pointer px-4 py-2 rounded-2xl transition-all duration-300
            ${isDark ? "hover:bg-[#13253d]" : "hover:bg-white"}
          `}
        >
          {/* Avatar */}
          <div className={`p-2 rounded-full transition-all ${isDark ? "bg-[#13253d]" : "bg-white"}`}>
            <RxAvatar size={26} className={isDark ? "text-white" : "text-gray-700"} />
          </div>

          {/* User Info */}
          <div className="flex flex-col text-left">
            <p className={`text-sm font-semibold ${isDark ? "text-white" : "text-gray-800"}`}>
              {user?.name || ""}
            </p>
            <p className={`text-xs ${isDark ? "text-gray-400" : "text-gray-500"}`}>
              {user?.email || ""}
            </p>
          </div>

          {/* Dropdown Icon */}
          <FiChevronDown
            className={`transition-all duration-300 ${
              isDark ? "text-gray-300" : "text-gray-600"
            } ${isUserMenuOpen ? "rotate-180" : ""}`}
          />
        </div>

        {/* ================= DROPDOWN ================= */}
        {isUserMenuOpen && (
          <div
            className={`
              absolute right-0 mt-3 w-60 rounded-2xl shadow-2xl overflow-hidden z-50 transition-all duration-300
              ${isDark ? "bg-[#0f172a]" : "bg-white"}
            `}
          >
            {/* THEME TOGGLE */}
            <div
              className={`flex items-center justify-between px-5 py-4 cursor-pointer transition-all duration-300 ${
                isDark ? "hover:bg-[#13253d]" : "hover:bg-gray-100"
              }`}
            >
              <div className="flex items-center gap-3">
                {theme === "light" ? (
                  <FiSun className="text-yellow-500" size={18} />
                ) : (
                  <FiMoon className="text-blue-400" size={18} />
                )}
                <span className={`text-sm font-medium ${isDark ? "text-white" : "text-black"}`}>
                  {theme === "light" ? "Light Theme" : "Dark Theme"}
                </span>
              </div>

              <button
                onClick={toggleTheme}
                className={`w-12 h-6 flex items-center rounded-full p-1 transition-all duration-300 ${
                  theme === "dark" ? "bg-blue-500 justify-end" : "bg-gray-300 justify-start"
                }`}
              >
                <div className="w-4 h-4 bg-white rounded-full" />
              </button>
            </div>

            {/* COST ANALYSIS BUTTON */}
            <button
              onClick={() => {
                setIsCostModalOpen(true);
                setIsUserMenuOpen(false);
              }}
              className={`w-full text-left px-5 py-3 text-sm cursor-pointer transition-all duration-300 flex items-center gap-2 ${
                isDark ? "text-white hover:bg-[#13253d]" : "text-gray-800 hover:bg-gray-100"
              }`}
            >
              <FiDollarSign size={16} />
              Cost Analysis
            </button>

            {/* LOGOUT */}
            <div
              className={`px-5 py-3 text-sm cursor-pointer transition-all duration-300 ${
                isDark ? "hover:bg-red-900/20" : "hover:bg-red-50"
              } text-red-500`}
              onClick={() => logout()}
            >
              Logout
            </div>
          </div>
        )}
      </div>

      {/* ================= COST ANALYSIS MODAL (Table UI) ================= */}
      {isCostModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black bg-opacity-50 backdrop-blur-sm">
          <div
            className={`
              relative w-full max-w-4xl max-h-[85vh] rounded-2xl shadow-xl flex flex-col
              ${isDark ? "bg-[#041222] border border-[#1e2f44]" : "bg-white border border-gray-200"}
            `}
          >
            {/* Modal Header */}
            <div className="flex justify-between items-center p-5 border-b border-gray-200 dark:border-gray-700">
              <h3
                className={`text-xl font-semibold flex items-center gap-2 ${
                  isDark ? "text-white" : "text-gray-800"
                }`}
              >
                <FiDollarSign className="text-yellow-500" />
                Cost Analysis
              </h3>
              <button
                onClick={() => setIsCostModalOpen(false)}
                className={`p-1 rounded-full transition-colors ${
                  isDark
                    ? "text-gray-400 hover:text-white hover:bg-gray-700"
                    : "text-gray-500 hover:text-gray-900 hover:bg-gray-100"
                }`}
              >
                <FiX size={20} />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-5 overflow-y-auto flex-1">
              {loadingCost ? (
                <p className={`text-sm ${isDark ? "text-gray-400" : "text-gray-500"}`}>
                  Loading cost analysis...
                </p>
              ) : errorCost ? (
                <p className={`text-sm text-red-500`}>{errorCost}</p>
              ) : costData.length === 0 ? (
                <p className={`text-sm ${isDark ? "text-gray-400" : "text-gray-500"}`}>
                  No cost analysis entries found.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr
                        className={`border-b ${
                          isDark ? "border-gray-700 text-gray-300" : "border-gray-200 text-gray-600"
                        }`}
                      >
                        <th className="text-left py-2 px-3 font-medium">Date</th>
                        <th className="text-left py-2 px-3 font-medium">User</th>
                        <th className="text-left py-2 px-3 font-medium">Status</th>
                        <th className="text-center py-2 px-3 font-medium">Tokens</th>
                        <th className="text-right py-2 px-3 font-medium">Cost</th>
                        <th className="text-center py-2 px-3 font-medium">Details</th>
                      </tr>
                    </thead>
                    <tbody>
                      {costData.map((item) => {
                        const expanded = expandedRows[item._id];
                        return (
                          <React.Fragment key={item._id}>
                            {/* Main row */}
                            <tr
                              className={`border-b ${
                                isDark ? "border-gray-700 hover:bg-[#13253d]" : "border-gray-100 hover:bg-gray-50"
                              }`}
                            >
                              <td className="py-3 px-3 whitespace-nowrap">
                                {new Date(item.createdAt).toLocaleDateString()}
                              </td>
                              <td className="py-3 px-3">
                                <p className="font-medium">{item.user?.name || "—"}</p>
                                <p className="text-xs opacity-70">{item.user?.email || ""}</p>
                              </td>
                              <td className="py-3 px-3">{item.status || "—"}</td>
                              <td className="py-3 px-3 text-center">
                                {item.total_tokens_used?.toLocaleString() ?? "—"}
                              </td>
                              <td className="py-3 px-3 text-right font-mono">
                                ${item.total_cost?.toFixed(4) ?? "0.0000"}
                              </td>
                              <td className="py-3 px-3 text-center">
                                <button
                                  onClick={() => toggleExpand(item._id)}
                                  className={`p-1 rounded transition-colors ${
                                    isDark ? "hover:bg-gray-700" : "hover:bg-gray-200"
                                  }`}
                                >
                                  <FiChevronRight
                                    size={18}
                                    className={`transition-transform ${
                                      expanded ? "rotate-90" : ""
                                    }`}
                                  />
                                </button>
                              </td>
                            </tr>

                            {/* Expanded breakdown row */}
                            {expanded && item.cost_analysis && (
                              <tr className={isDark ? "bg-[#0a1a2e]" : "bg-gray-50"}>
                                <td colSpan={6} className="p-4">
                                  <table className="w-full text-xs">
                                    <thead>
                                      <tr
                                        className={`border-b ${
                                          isDark ? "border-gray-700 text-gray-400" : "border-gray-300 text-gray-500"
                                        }`}
                                      >
                                        <th className="text-left py-1 px-2">Model / Service</th>
                                        <th className="text-right py-1 px-2">Input Tokens</th>
                                        <th className="text-right py-1 px-2">Output Tokens</th>
                                        <th className="text-right py-1 px-2">Total Tokens</th>
                                        <th className="text-right py-1 px-2">Cost</th>
                                      </tr>
                                    </thead>
                                    <tbody>
                                      {item.cost_analysis.map((modelObj, i) => {
                                        // modelObj looks like: { "gpt-4": { input_tokens, output_tokens, ... } }
                                        const modelName = Object.keys(modelObj)[0];
                                        const details = modelObj[modelName] || {};
                                        return (
                                          <tr key={i} className="border-b border-transparent">
                                            <td className="py-1 px-2 font-medium">{modelName}</td>
                                            <td className="py-1 px-2 text-right">
                                              {details.input_tokens?.toLocaleString() ?? "—"}
                                            </td>
                                            <td className="py-1 px-2 text-right">
                                              {details.output_tokens?.toLocaleString() ?? "—"}
                                            </td>
                                            <td className="py-1 px-2 text-right">
                                              {details.total_tokens?.toLocaleString() ?? "—"}
                                            </td>
                                            <td className="py-1 px-2 text-right font-mono">
                                              ${details.total_cost?.toString() ?? "0"}
                                            </td>
                                          </tr>
                                        );
                                      })}
                                    </tbody>
                                  </table>
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="p-4 border-t border-gray-200 dark:border-gray-700 flex justify-end">
              <button
                onClick={() => setIsCostModalOpen(false)}
                className={`
                  px-4 py-2 rounded-lg text-sm font-medium transition-all
                  ${isDark ? "bg-gray-700 hover:bg-gray-600 text-white" : "bg-gray-200 hover:bg-gray-300 text-gray-800"}
                `}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </nav>
  );
}

export default Navbar;