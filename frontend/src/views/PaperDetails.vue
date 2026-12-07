<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const paper = ref(null)
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    const response = await fetch(
      `http://127.0.0.1:8000/api/papers/${encodeURIComponent(route.params.id)}`
    )

    if (!response.ok) {
      throw new Error('Paper not found')
    }

    const data = await response.json()

    if (data.error) {
      throw new Error(data.error)
    }

    paper.value = data
  } catch (err) {
    error.value = 'Unable to load paper details.'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="details-page">
    <button class="back-button" @click="router.push('/papers')">
      ← Back to My Papers
    </button>

    <p v-if="loading">Loading paper details...</p>
    <p v-else-if="error">{{ error }}</p>

    <section v-else-if="paper" class="details-card">
      <h1>{{ paper.title || 'Untitled Paper' }}</h1>

      <div class="metadata">
        <p><strong>Authors:</strong> {{ paper.authors.join(', ') || 'Unavailable' }}</p>
        <p><strong>Journal:</strong> {{ paper.journal || 'Unavailable' }}</p>
        <p><strong>Publisher:</strong> {{ paper.publisher || 'Unavailable' }}</p>
        <p><strong>Year:</strong> {{ paper.year || 'Unavailable' }}</p>
        <p><strong>Volume:</strong> {{ paper.volume || 'Unavailable' }}</p>
        <p><strong>Issue:</strong> {{ paper.issue || 'Unavailable' }}</p>
        <p><strong>Pages:</strong> {{ paper.pages || 'Unavailable' }}</p>
        <p><strong>DOI:</strong> {{ paper.doi || 'Unavailable' }}</p>
      </div>

      <hr />

      <h2>Abstract</h2>
      <p class="abstract">
        {{ paper.abstract || 'Abstract unavailable.' }}
      </p>

      <h2>Keywords</h2>
      <div class="keywords">
        <span v-for="keyword in paper.keywords" :key="keyword">
          {{ keyword }}
        </span>
        <p v-if="!paper.keywords.length">No keywords available.</p>
      </div>
    </section>
  </main>
</template>

<style scoped>
.details-page {
  flex: 1;
  min-width: 0;
  padding: 40px;
  background: #f5f7fb;
}

.back-button {
  border: none;
  background: none;
  color: #38547c;
  font-size: 14px;
  cursor: pointer;
  margin-bottom: 25px;
}

.details-card {
  background: white;
  padding: 32px;
  border-radius: 12px;
  border: 1px solid #e5eaf1;
}

h1 {
  color: #24344d;
  font-size: 25px;
  line-height: 1.5;
  margin-bottom: 24px;
}

.metadata p {
  color: #596579;
  margin-bottom: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

hr {
  border: none;
  border-top: 1px solid #e5eaf1;
  margin: 25px 0;
}

h2 {
  color: #24344d;
  font-size: 19px;
  margin: 22px 0 12px;
}

.abstract {
  color: #596579;
  line-height: 1.8;
  white-space: pre-line;
}

.keywords {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.keywords span {
  background: #edf2fa;
  color: #38547c;
  padding: 7px 11px;
  border-radius: 5px;
  font-size: 12px;
}

@media (max-width: 650px) {
  .details-page {
    padding: 22px;
  }

  .details-card {
    padding: 20px;
  }
}
</style>
