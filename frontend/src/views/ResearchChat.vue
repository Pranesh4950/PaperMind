<script setup>
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import katex from 'katex'
import 'katex/dist/katex.min.css'

const route = useRoute()

const question = ref('')
const loading = ref(false)
const error = ref('')
const conversationId = ref(null)

const welcomeMessage = {
  role: 'assistant',
  content: 'Hello! I am PaperMind. Ask me anything about your research papers.',
  sources: {}
}

const messages = ref([{ ...welcomeMessage }])

// Markdown and KaTeX configuration
marked.use({
  extensions: [
    {
      name: 'mathBlock',
      level: 'block',
      start(src) {
        return src.indexOf('$$')
      },
      tokenizer(src) {
        const match = /^\$\$([\s\S]+?)\$\$(?:\n|$)/.exec(src)

        if (match) {
          return {
            type: 'mathBlock',
            raw: match[0],
            text: match[1].trim()
          }
        }
      },
      renderer(token) {
        return `<div class="math-block">${katex.renderToString(token.text, {
          throwOnError: false,
          displayMode: true
        })}</div>`
      }
    },
    {
      name: 'mathInline',
      level: 'inline',
      start(src) {
        return src.indexOf('$')
      },
      tokenizer(src) {
        const match = /^\$([^$\n]+?)\$/.exec(src)

        if (match) {
          return {
            type: 'mathInline',
            raw: match[0],
            text: match[1]
          }
        }
      },
      renderer(token) {
        return katex.renderToString(token.text, {
          throwOnError: false
        })
      }
    }
  ]
})

function renderMarkdown(content) {
  const html = marked.parse(content || '')
  return DOMPurify.sanitize(html)
}


// Load an existing conversation
async function loadConversation(id) {
  if (!id) {
    conversationId.value = null
    messages.value = [{ ...welcomeMessage }]
    return
  }

  loading.value = true
  error.value = ''

  try {
    const response = await fetch(
      `http://127.0.0.1:8000/api/conversations/${id}`
    )

    if (!response.ok) {
      throw new Error('Failed to load conversation')
    }

    const data = await response.json()

    conversationId.value = data.id

    messages.value = data.messages.map(message => ({
      role: message.role,
      content: message.content,
      sources: message.sources || {}
    }))

  } catch (err) {
    error.value = err.message || 'Could not load conversation'

  } finally {
    loading.value = false
  }
}


// Watch URL changes when selecting conversations
watch(
  () => route.fullPath,
  () => {
    const id = route.query.conversation

    if (id) {
      loadConversation(id)
    } else {
      conversationId.value = null
      messages.value = [{ ...welcomeMessage }]
      question.value = ''
      error.value = ''
    }
  },
  { immediate: true }
)


// Send a new message
async function sendMessage() {
  const userQuestion = question.value.trim()

  if (!userQuestion || loading.value) return

  messages.value.push({
    role: 'user',
    content: userQuestion
  })

  question.value = ''
  error.value = ''
  loading.value = true

  try {
    const response = await fetch('http://127.0.0.1:8000/api/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        question: userQuestion,
        conversation_id: conversationId.value
      })
    })

    if (!response.ok) {
      throw new Error('Failed to get an answer')
    }

    const data = await response.json()

    if (data.error) {
      throw new Error(data.error)
    }

    conversationId.value = data.conversation_id
    window.dispatchEvent(new Event('conversation-created'))

    messages.value.push({
      role: 'assistant',
      content: data.answer,
      sources: data.sources || {}
    })

  } catch (err) {
    error.value = err.message || 'Something went wrong.'

  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="chat-page">

    <header class="chat-header">
      <h1>Research Chat</h1>
      <p>Ask questions and explore insights from your research papers.</p>
    </header>

    <section class="chat-container">

      <div class="chat-messages">

        <div
          v-for="(message, index) in messages"
          :key="index"
          :class="['message', message.role]"
        >
<div class="message-content">
  <div
    class="markdown-content"
    v-html="renderMarkdown(message.content)"
  ></div>
</div>
          <div
            v-if="message.role === 'assistant' && Object.keys(message.sources || {}).length"
            class="sources"
          >
            <h4>Sources</h4>

            <div
              v-for="(source, label) in message.sources"
              :key="label"
              class="source-item"
            >
              <strong>{{ label }} {{ source.title }}</strong>
              <p>Pages: {{ source.pages.join(', ') }}</p>
            </div>
          </div>
        </div>

        <p v-if="loading" class="loading">
          PaperMind is researching your papers...
        </p>

        <p v-if="error" class="error">
          {{ error }}
        </p>

      </div>

      <form class="chat-input-area" @submit.prevent="sendMessage">

        <textarea
          v-model="question"
          placeholder="Ask a question about your research papers..."
          rows="2"
          @keydown.enter.exact.prevent="sendMessage"
        ></textarea>

        <button type="submit" :disabled="!question.trim() || loading">
          {{ loading ? 'Thinking...' : 'Send' }}
        </button>

      </form>

    </section>
  </main>
</template>

<style scoped>
.chat-page {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  padding: 40px;
  background: #f5f7fb;
}

.chat-header h1 {
  font-size: 28px;
  color: #17243a;
}

.chat-header p {
  color: #718096;
  margin-top: 8px;
}

.chat-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: white;
  border: 1px solid #e5eaf1;
  border-radius: 12px;
  margin-top: 30px;
  min-height: 400px;
}

.chat-messages {
  flex: 1;
  padding: 25px;
  overflow-y: auto;
}

.message {
  display: flex;
  flex-direction: column;
  margin-bottom: 22px;
}

.message.assistant {
  align-items: flex-start;
}

.message.user {
  align-items: flex-end;
}

.message-content {
  max-width: 80%;
  padding: 14px 18px;
  border-radius: 10px;
  background: #edf2fa;
  color: #26364f;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.message.user .message-content {
  background: #304767;
  color: white;
}

.sources {
  margin-top: 12px;
  max-width: 80%;
  width: 100%;
}

.sources h4 {
  color: #304767;
  margin-bottom: 10px;
}

.source-item {
  background: #f5f7fb;
  border: 1px solid #e5eaf1;
  padding: 12px;
  border-radius: 8px;
  margin-bottom: 8px;
  font-size: 13px;
  color: #46566e;
}

.source-item p {
  margin-top: 6px;
  color: #718096;
}

.loading {
  color: #718096;
  margin-bottom: 15px;
}

.error {
  color: #dc2626;
  margin-bottom: 15px;
}

.chat-input-area {
  display: flex;
  gap: 12px;
  padding: 20px;
  border-top: 1px solid #e5eaf1;
}

textarea {
  flex: 1;
  resize: none;
  padding: 13px;
  border: 1px solid #dce2eb;
  border-radius: 8px;
  font-family: inherit;
  outline: none;
}

button {
  padding: 0 25px;
  border: none;
  border-radius: 8px;
  background: #304767;
  color: white;
  cursor: pointer;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

@media (max-width: 650px) {
  .chat-page {
    padding: 22px;
  }

  .chat-input-area {
    flex-direction: column;
  }

  button {
    padding: 12px;
  }

  .message-content,
  .sources {
    max-width: 100%;
  }
}

.markdown-content {
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.markdown-content :deep(h1),
.markdown-content :deep(h2),
.markdown-content :deep(h3) {
  margin: 16px 0 10px;
  color: #24344d;
}

.markdown-content :deep(p) {
  margin-bottom: 12px;
}

.markdown-content :deep(ul),
.markdown-content :deep(ol) {
  padding-left: 24px;
  margin-bottom: 12px;
}

.markdown-content :deep(li) {
  margin-bottom: 7px;
}

.markdown-content :deep(strong) {
  color: #24344d;
}

.markdown-content :deep(code) {
  background: #e9eef5;
  padding: 2px 5px;
  border-radius: 4px;
}

.markdown-content :deep(pre) {
  background: #e9eef5;
  padding: 12px;
  border-radius: 8px;
  overflow-x: auto;
}

.markdown-content :deep(blockquote) {
  border-left: 3px solid #8298b8;
  padding-left: 12px;
  color: #596579;
}

.markdown-content :deep(.math-block) {
  margin: 16px 0;
  text-align: center;
  overflow-x: auto;
}

.markdown-content :deep(.katex) {
  font-size: 1.05em;
}

</style>
