import React, { useState, useEffect, useRef } from 'react';
import { ConfigProvider, theme } from 'antd';
import RAGChat from './components/RAGChat';

const App = () => {
  return (
    <ConfigProvider
      theme={{
        algorithm: theme.defaultAlgorithm,
        token: {
          colorPrimary: '#667eea',
          borderRadius: 8,
        },
      }}
    >
      <div style={{
        minHeight: '100vh',
        background: 'linear-gradient(135deg, #f5f7fa 0%, #e4e8f0 100%)',
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        padding: '20px'
      }}>
        <RAGChat />
      </div>
    </ConfigProvider>
  );
};

export default App;
