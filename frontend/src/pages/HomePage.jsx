import React from 'react';

const HomePage = () => (
  <section className="relative min-h-[calc(100vh-7rem)] flex items-center justify-center px-4 py-16 overflow-hidden">

    <div className="relative max-w-6xl text-center">
      <h1 className="text-5xl sm:text-7xl md:text-8xl lg:text-[7.5rem] text-white leading-[0.95] mb-10">
        Smart Care,
        <br />
        Made <span className="text-brand">Simple</span>
      </h1>

      <p className="mx-auto max-w-3xl text-lg md:text-2xl text-gray-300 leading-relaxed">
        Share your symptoms, get instant AI guidance, and connect with the right doctor.
      </p>
    </div>
  </section>
);

export default HomePage;
