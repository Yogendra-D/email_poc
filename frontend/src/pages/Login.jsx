import React, { useState } from "react";
import {
    FiMail,
    FiLock,
    FiUser,
    FiArrowRight,
} from "react-icons/fi";

import aiHorizon from "../assets/aiHorizon.png";

import useAuthStore from '../store/useAuth.store.js'

import toast from 'react-hot-toast';



function AuthPage() {
    
    const { login, register } = useAuthStore();
    const [isLogin, setIsLogin] = useState(true);
    const [theme, setTheme] = useState("dark");

   const [formData, setFormData] = useState({
        name: "",
        email: "",
        password: "",
        confirmPassword: "",
    });


    const isDark = theme === "dark";



    const handleLogin = async (email, password) => {
        const result = await login(email, password);
        if (!result.success) {
            toast.error(result.message);
        }

        console.log("Login result: ", result);
    };

    const handleRegister = async (name, email, password, confirmPassword) => {
        const result = await register(name, email, password, confirmPassword);
        if(password !== confirmPassword) {
            toast.error("Passwords do not match");
            return;
        }
        console.log("Register result: ", result);
        if (!result.success) {
            toast.error(result.message);
        }
    };


    return (
        <div
            className={`
        min-h-screen
        flex
        items-center
        justify-center
        px-6
        transition-all
        duration-300

        ${isDark
                    ? "bg-[#020817]"
                    : "bg-[#eef3f9]"
                }
      `}
        >

            {/* ================= CONTAINER ================= */}

            <div
                className={`
          w-full
          max-w-6xl
          min-h-175
          rounded-4xl
          overflow-hidden
          shadow-2xl
          grid
          grid-cols-1
          lg:grid-cols-2
          transition-all
          duration-300

          ${isDark
                        ? "bg-[#081120]"
                        : "bg-white"
                    }
        `}
            >

                {/* ================= LEFT SIDE ================= */}

                <div
                    className={`
            hidden
            lg:flex
            flex-col
            justify-between
            p-12
            relative
            overflow-hidden

            ${isDark
                            ? "bg-[#0d1b2f]"
                            : "bg-[#f4f7fb]"
                        }
          `}
                >

                    {/* Gradient Blur */}
                    <div className="absolute w-72 h-72 rounded-full bg-blue-500/20 blur-3xl top-[-50px] left-[-50px]" />

                    <div className="relative z-10">

                        {/* Logo */}
                        <img
                            src={aiHorizon}
                            alt="AI Horizon"
                            className="w-40 object-contain"
                        />

                        {/* Text */}
                        <div className="mt-20">

                            <h1
                                className={`
                  text-5xl
                  font-semibold
                  leading-tight

                  ${isDark
                                        ? "text-white"
                                        : "text-[#1f2937]"
                                    }
                `}
                            >
                                Smart Email
                                <br />
                                Analyzer Platform
                            </h1>

                            <p
                                className={`
                  mt-6
                  text-lg
                  leading-relaxed
                  max-w-md

                  ${isDark
                                        ? "text-gray-400"
                                        : "text-gray-600"
                                    }
                `}
                            >
                                AI powered email summarization, sentiment
                                analysis and multi-intent identification
                                platform for modern teams.
                            </p>
                        </div>
                    </div>

                    {/* Bottom */}
                    <div className="relative z-10">

                        <div
                            className={`
                flex
                items-center
                gap-3
                px-5
                py-4
                rounded-2xl
                backdrop-blur-xl

                ${isDark
                                    ? "bg-white/5"
                                    : "bg-white"
                                }
              `}
                        >

                            <div className="w-12 h-12 rounded-full bg-blue-500 flex items-center justify-center text-white font-bold">
                                AI
                            </div>

                            <div>

                                <p
                                    className={`
                    font-medium

                    ${isDark
                                            ? "text-white"
                                            : "text-black"
                                        }
                  `}
                                >
                                    AI Horizon
                                </p>

                                <p
                                    className={`
                    text-sm

                    ${isDark
                                            ? "text-gray-400"
                                            : "text-gray-500"
                                        }
                  `}
                                >
                                    Secure AI Workflow
                                </p>
                            </div>
                        </div>
                    </div>
                </div>

                {/* ================= RIGHT SIDE ================= */}

                <div className="flex items-center justify-center p-8 lg:p-14">

                    <div className="w-full max-w-md">

                        {/* Top */}

                        <div className="flex items-center justify-between mb-10">

                            <div>

                                <h2
                                    className={`
                    text-4xl
                    font-semibold

                    ${isDark
                                            ? "text-white"
                                            : "text-[#1f2937]"
                                        }
                  `}
                                >
                                    {
                                        isLogin
                                            ? "Welcome Back"
                                            : "Create Account"
                                    }
                                </h2>

                                <p
                                    className={`
                    mt-2
                    text-sm

                    ${isDark
                                            ? "text-gray-400"
                                            : "text-gray-500"
                                        }
                  `}
                                >
                                    {
                                        isLogin
                                            ? "Login to continue your workflow"
                                            : "Signup and start using AI Horizon"
                                    }
                                </p>
                            </div>

                            {/* Theme Toggle */}

                            <button
                                onClick={() =>
                                    setTheme(
                                        isDark
                                            ? "light"
                                            : "dark"
                                    )
                                }
                                className={`
                  w-14
                  h-8
                  rounded-full
                  flex
                  items-center
                  px-1
                  transition-all
                  cursor-pointer

                  ${isDark
                                        ? "bg-blue-500 justify-end"
                                        : "bg-gray-300 justify-start"
                                    }
                `}
                            >
                                <div className="w-6 h-6 rounded-full bg-white" />
                            </button>
                        </div>

                        {/* Form */}

                        <div className="space-y-5">

                            {/* Name */}

                            {!isLogin && (
                                <InputField
                                    icon={<FiUser />}
                                    placeholder="Full Name"
                                    isDark={isDark}
                                    value={formData.name}
                                    onChange={(e) => setFormData({...formData, name: e.target.value})}

                                />
                            )}

                            {/* Email */}

                            <InputField
                                icon={<FiMail />}
                                placeholder="Email Address"
                                isDark={isDark}
                                onChange={(e) => setFormData({...formData, email: e.target.value})}
                                value={formData.email}
                            />

                            {/* Password */}

                            <InputField
                                icon={<FiLock />}
                                placeholder="Password"
                                type="password"
                                isDark={isDark}
                                onChange={(e) => setFormData({...formData, password: e.target.value})}
                                value={formData.password}
                            />

                            {/* Confirm Password */}

                            {!isLogin && (
                                <InputField
                                    icon={<FiLock />}
                                    placeholder="Confirm Password"
                                    type="password"
                                    isDark={isDark}

                                    onChange={(e) => setFormData({...formData, confirmPassword: e.target.value})}
                                    value={formData.confirmPassword}
                                />
                            )}

                           

                            {/* Button */}

                            <button
                                className="
                  w-full
                  py-3.5
                  rounded-2xl
                  bg-blue-600
                  hover:bg-blue-700
                  text-white
                  font-medium
                  flex
                  items-center
                  justify-center
                  gap-2
                  transition-all
                  cursor-pointer
                "
                                onClick={() => {
                                    console.log("Clicked with data: ", formData);
                                    if (isLogin) {
                                        handleLogin(formData.email, formData.password);
                                    } else {
                                        handleRegister(formData.name, formData.email, formData.password, formData.confirmPassword);
                                    }
                                }}
                            >

                                
                                {
                                    isLogin
                                        ? "Login"
                                        : "Create Account"
                                }

                                <FiArrowRight />
                            </button>
                        </div>

                        {/* Switch */}

                        <div className="mt-10 text-center">

                            <p
                                className={`
                  text-sm

                  ${isDark
                                        ? "text-gray-400"
                                        : "text-gray-500"
                                    }
                `}
                            >
                                {
                                    isLogin
                                        ? "Don't have an account?"
                                        : "Already have an account?"
                                }

                                <button
                                    onClick={() => 
                                        setIsLogin(!isLogin)
                                       
                                    }
                                    className="ml-2 text-blue-500 hover:text-blue-600 font-medium cursor-pointer"
                                >
                                    {
                                        isLogin
                                            ? "Signup"
                                            : "Login"
                                    }
                                </button>
                            </p>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}

/* ================= INPUT FIELD ================= */

function InputField({
    icon,
    placeholder,
    type = "text",
    isDark,
    onChange,
    value,
}) {

    return (
        <div
            className={`
                flex
                items-center
                gap-4
                px-5
                h-14
                rounded-2xl
                transition-all

                ${
                    isDark
                        ? "bg-[#13253d]"
                        : "bg-[#f4f7fb]"
                }
            `}
        >

            <div
                className={`
                    text-lg

                    ${
                        isDark
                            ? "text-gray-400"
                            : "text-gray-500"
                    }
                `}
            >
                {icon}
            </div>

            <input
                type={type}
                placeholder={placeholder}
                onChange={onChange}
                value={value}
                className={`
                    flex-1
                    bg-transparent
                    outline-none
                    text-sm

                    ${
                        isDark
                            ? `
                                text-white
                                placeholder:text-gray-500
                              `
                            : `
                                text-black
                                placeholder:text-gray-400
                              `
                    }
                `}
            />
        </div>
        
    );
}

export default AuthPage;