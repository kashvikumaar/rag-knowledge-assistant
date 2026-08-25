import { useState } from "react";

function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const sendMessage = async () => {
    if (!input.trim()) return;

    const userMessage = { role: "user", content: input };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch("http://localhost:8080/ask", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ question: input })
      });

      const data = await res.json();

      const botMessage = {
        role: "bot",
        content: data.answer
      };

      setMessages((prev) => [...prev, botMessage]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "bot", content: "⚠️ Backend error" }
      ]);
    }

    setLoading(false);
  };

  return (
    <div style={styles.container}>
      <h1 style={styles.header}>CosmoChat.ai</h1>

      <p style={styles.subtext}>
        Ask questions about the universe based on the book <i>A Brief History of Time</i> by Stephen Hawking.
      </p>

      <div style={styles.chatBox}>
        {messages.map((msg, i) => (
          <div
            key={i}
            style={{
              ...styles.message,
              alignSelf: msg.role === "user" ? "flex-end" : "flex-start",
              textAlign: msg.role === "user" ? "right" : "left",
              background:
                msg.role === "user"
                  ? "linear-gradient(135deg, #ff9a9e, #fad0c4)"
                  : "#fff0f5",
              color: "#333"
            }}
          >
            {msg.content}
          </div>
        ))}

        {loading && (
          <div style={styles.botMessage}>💭 Thinking...</div>
        )}
      </div>

      <div style={styles.inputArea}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask something.."
          style={styles.input}
          onKeyDown={(e) => e.key === "Enter" && sendMessage()}
        />

        <button onClick={sendMessage} style={styles.button}>
          ➤
        </button>
      </div>
    </div>
  );
}

const styles = {
  container: {
    height: "100vh",
    display: "flex",
    flexDirection: "column",
    background: "linear-gradient(to bottom, #ffe4ec, #fff)",
    fontFamily: "Poppins, sans-serif"
  },
  header: {
    textAlign: "center",
    padding: "20px",
    fontFamily: "Playfair Display, serif",
    fontSize: "30px",
    color: "#d63384"
  },
  subtext: {
    textAlign: "center",
    marginTop: "-10px",
    marginBottom: "10px",
    color: "#888",
    fontSize: "14px"
  },
  chatBox: {
    flex: 1,
    padding: "20px",
    overflowY: "auto",
    display: "flex",
    flexDirection: "column",
    gap: "12px"
  },
  message: {
    padding: "12px 16px",
    borderRadius: "18px",
    maxWidth: "65%",
    fontSize: "15px",
    boxShadow: "0 2px 8px rgba(0,0,0,0.05)"
  },
  botMessage: {
    textAlign: "left",
    alignSelf: "flex-start",
    background: "#fff0f5",
    padding: "12px 16px",
    borderRadius: "18px"
  },
  inputArea: {
    display: "flex",
    padding: "15px",
    background: "#fff",
    borderTop: "1px solid #eee"
  },
  input: {
    flex: 1,
    padding: "12px",
    borderRadius: "20px",
    border: "1px solid #ddd",
    outline: "none",
    fontFamily: "Poppins"
  },
  button: {
    marginLeft: "10px",
    padding: "10px 18px",
    borderRadius: "50%",
    border: "none",
    background: "#ff85a2",
    color: "white",
    fontSize: "18px",
    cursor: "pointer"
  }
};

export default App;