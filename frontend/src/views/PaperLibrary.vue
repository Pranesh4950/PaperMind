<script setup>
import { ref, computed, onMounted } from 'vue'

const papers = ref([])
const loading = ref(true)
const error = ref('')
const searchQuery = ref('')

onMounted(async () => {
  try {
    const response = await fetch('http://127.0.0.1:8000/api/papers')

    if (!response.ok) {
      throw new Error('Failed to fetch papers')
    }

    const data = await response.json()
    papers.value = data.papers
  } catch (err) {
    error.value = 'Unable to load research papers. Please check the backend.'
  } finally {
    loading.value = false
  }
})

const filteredPapers = computed(() => {
  const query = searchQuery.value.toLowerCase()

  return papers.value.filter(paper =>
    paper.title?.toLowerCase().includes(query) ||
    paper.authors?.some(author => author.toLowerCase().includes(query)) ||
    paper.keywords?.some(keyword => keyword.toLowerCase().includes(query))
  )
})
</script>

<template>
  <main class="paper-library">
    <header>
      <h1>My Papers</h1>
      <p>Explore and manage your research collection.</p>
    </header>

    <div class="library-info">
      <h3>{{ papers.length }} Research Papers</h3>
      <input
        v-model="searchQuery"
        type="text"
        placeholder="Search papers, authors, keywords..."
      />
    </div>

    <p v-if="loading">Loading papers...</p>
    <p v-else-if="error">{{ error }}</p>

    <div v-else-if="filteredPapers.length" class="paper-grid">
<article
  v-for="paper in filteredPapers"
  :key="paper.id"
  class="paper-card"
  @click="$router.push(`/papers/${encodeURIComponent(paper.id)}`)"
>
        <h3>{{ paper.title || 'Untitled Paper' }}</h3>

        <p class="authors">
          {{ paper.authors.join(', ') || 'Authors unavailable' }}
        </p>

        <p class="journal">
          {{ paper.journal || 'Journal unavailable' }}
          <span v-if="paper.year"> · {{ paper.year }}</span>
        </p>


        <div class="keywords">
          <span v-for="keyword in paper.keywords.slice(0, 3)" :key="keyword">
            {{ keyword }}
          </span>
        </div>
      </article>
    </div>

    <p v-else>No matching papers found.</p>
  </main>
</template>

<style scoped>
.paper-library {
  flex: 1;
  padding: 40px;
  background: #f5f7fb;
  min-width: 0;
}

header h1 {
  font-size: 28px;
  color: #17243a;
}

header p {
  color: #718096;
  margin-top: 8px;
}

.library-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin: 30px 0 24px;
  gap: 20px;
}

.library-info h3 {
  color: #26364f;
}

.library-info input {
  width: 320px;
  padding: 12px 15px;
  border: 1px solid #dce2eb;
  border-radius: 8px;
  outline: none;
}

.paper-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 20px;
}

.paper-card {
  background: white;
  padding: 22px;
  border: 1px solid #e5eaf1;
  border-radius: 12px;
  cursor: pointer;
  transition: box-shadow 0.2s ease;
}

.paper-card:hover {
  box-shadow: 0 5px 18px rgba(0, 0, 0, 0.08);
}

.paper-card h3 {
  color: #24344d;
  font-size: 17px;
  line-height: 1.5;
}

.authors {
  color: #52647d;
  font-size: 13px;
  margin-top: 12px;
}

.journal {
  color: #718096;
  font-size: 12px;
  margin-top: 8px;
}

.abstract {
  color: #596579;
  font-size: 13px;
  line-height: 1.6;
  margin-top: 15px;
}

.keywords {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 16px;
}

.keywords span {
  background: #edf2fa;
  color: #38547c;
  padding: 5px 9px;
  border-radius: 5px;
  font-size: 11px;
}

@media (max-width: 650px) {
  .paper-library {
    padding: 22px;
  }

  .library-info {
    align-items: stretch;
    flex-direction: column;
  }

  .library-info input {
    width: 100%;
  }
}
</style>
