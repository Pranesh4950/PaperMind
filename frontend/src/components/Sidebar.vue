<template>
  <aside class="sidebar">

    <div class="logo">
      <h2>📚 PaperMind</h2>
      <p>Research Intelligence</p>
    </div>

    <div class="menu">
      <p class="menu-heading">WORKSPACE</p>

      <RouterLink to="/" class="menu-item">
        <span>⌂</span> Dashboard
      </RouterLink>

      <RouterLink to="/papers" class="menu-item">
        <span>📄</span> My Papers
      </RouterLink>

      <RouterLink to="/chat" class="menu-item">
        <span>💬</span> Research Chat
      </RouterLink>

      <button class="new-chat-button" @click="startNewChat">
  <span>＋</span> New Chat
</button>

    </div>

    <!-- Chat History -->
    <div class="history">

      <div class="history-heading">
        <p>CHAT HISTORY</p>
        <button @click="fetchConversations" title="Refresh">↻</button>
      </div>

      <div v-if="loading" class="history-info">
        Loading chats...
      </div>

      <div v-else-if="conversations.length === 0" class="history-info">
        No previous chats
      </div>

    <div
  v-for="conversation in conversations"
  :key="conversation.id"
  class="history-item"
  @click="openConversation(conversation.id)"
  :title="conversation.title"
>
  <span class="conversation-title">
    {{ conversation.title }}
  </span>

  <button
    class="delete-chat"
    title="Delete chat"
    @click.stop="deleteConversation(conversation.id)"
  >
    ×
  </button>
</div>

    </div>

    <div class="sidebar-footer">
      <p>PaperMind v1.0</p>
    </div>

  </aside>
</template>

<script setup>
import { ref, onMounted,onUnmounted } from 'vue'
import { useRouter,useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

const conversations = ref([])
const loading = ref(false)

async function fetchConversations() {
  loading.value = true

  try {
    const response = await fetch(
      'http://127.0.0.1:8000/api/conversations'
    )

    if (!response.ok) {
      throw new Error('Failed to load conversations')
    }

    conversations.value = await response.json()

  } catch (error) {
    console.error('Chat history error:', error)
  } finally {
    loading.value = false
  }
}

function startNewChat() {
  router.push({
    path: '/chat',
    query: { new: Date.now() }
  })
}

async function deleteConversation(id) {
  const confirmed = confirm('Are you sure you want to delete this chat?')

  if (!confirmed) return

  try {
    const response = await fetch(
      `http://127.0.0.1:8000/api/conversations/${id}`,
      { method: 'DELETE' }
    )

    if (!response.ok) {
      throw new Error('Failed to delete conversation')
    }

    conversations.value = conversations.value.filter(
      conversation => conversation.id !== id
    )

    if (String(route.query.conversation) === String(id)) {
  router.push('/chat')
}


  } catch (error) {
    console.error('Delete chat error:', error)
    alert('Could not delete chat. Please try again.')
  }
}

function openConversation(id) {
  router.push({
    path: '/chat',
    query: { conversation: id }
  })
}

onMounted(() => {
  fetchConversations()

  window.addEventListener('conversation-created', fetchConversations)
})

onUnmounted(() => {
  window.removeEventListener('conversation-created', fetchConversations)
})
</script>

<style scoped>
.sidebar {
  width: 250px;
  height: 100vh;
  background: #17243b;
  color: white;
  padding: 25px 18px;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  overflow: hidden;
}

.logo {
  margin-bottom: 45px;
}

.logo h2 {
  margin: 0;
  font-size: 23px;
}

.logo p {
  color: #aab6ca;
  font-size: 12px;
}

.menu-heading {
  color: #8290a8;
  font-size: 11px;
  letter-spacing: 1px;
  margin-bottom: 15px;
}

.menu-item {
  display: block;
  color: #cbd5e1;
  text-decoration: none;
  padding: 13px;
  margin-bottom: 8px;
  border-radius: 7px;
  font-size: 14px;
}

.menu-item span {
  margin-right: 10px;
}

.menu-item:hover,
.menu-item.active {
  background: #30415e;
  color: white;
}

.history {
  margin-top: 30px;
  flex: 1;
  overflow-y: auto;
}

.history-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  color: #8290a8;
  font-size: 11px;
  letter-spacing: 1px;
  margin-bottom: 12px;
}

.history-heading p {
  margin: 0;
}

.history-heading button {
  background: none;
  border: none;
  color: #aab6ca;
  font-size: 18px;
  cursor: pointer;
}

.history-item {
  color: #cbd5e1;
  padding: 11px;
  margin-bottom: 5px;
  border-radius: 7px;
  font-size: 13px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-item:hover {
  background: #30415e;
  color: white;
}

.history-info {
  color: #8290a8;
  font-size: 12px;
  padding: 10px;
}

.sidebar-footer {
  margin-top: auto;
  color: #8290a8;
  font-size: 12px;
  padding-top: 15px;
}

.router-link-active {
  background: #30415e;
  color: white;
}

.new-chat-button {
  display: block;
  width: 100%;
  text-align: left;
  color: white;
  background: #304767;
  border: none;
  padding: 12px 13px;
  margin-top: 12px;
  border-radius: 7px;
  font-size: 14px;
  cursor: pointer;
}

.new-chat-button span {
  margin-right: 10px;
}

.new-chat-button:hover {
  background: #405a7d;
}
</style>
