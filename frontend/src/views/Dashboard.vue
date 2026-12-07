<template>
  <main class="dashboard">

    <header class="header">
      <div>
        <h1>Dashboard</h1>
        <p>Welcome to your research workspace.</p>
      </div>

      <button class="chat-button">+ New Research Chat</button>
    </header>

    <section class="stats">

      <div class="stat-card">
        <p>Total Papers</p>
        <h2>20</h2>
        <span>Research collection</span>
      </div>

      <div class="stat-card">
        <p>Total Chunks</p>
        <h2>735</h2>
        <span>Indexed text segments</span>
      </div>

      <div class="stat-card">
        <p>Search Engine</p>
        <h2>Active</h2>
        <span>Hybrid retrieval</span>
      </div>

    </section>

    <section class="content-card">
      <h2>Welcome to PaperMind</h2>

      <p>
        Your intelligent research assistant for exploring,
        understanding and analyzing research papers.
      </p>

      <div class="quick-actions">
        <div class="action-card">
          <h3>📄 Explore Papers</h3>
          <p>Browse your research paper collection.</p>
        </div>

        <div class="action-card">
          <h3>💬 Ask Questions</h3>
          <p>Ask questions and get answers with citations.</p>
        </div>
      </div>
    </section>

  </main>
</template>

<style scoped>
.dashboard {
  flex: 1;
  padding: 35px;
  background: #f5f7fb;
  min-height: 100vh;
  box-sizing: border-box;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 35px;
}

.header h1 {
  margin: 0;
  color: #17243b;
}

.header p {
  color: #718096;
}

.chat-button {
  background: #3157a4;
  color: white;
  border: none;
  padding: 12px 18px;
  border-radius: 7px;
  cursor: pointer;
}

.stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 20px;
  margin-bottom: 30px;
}

.stat-card,
.content-card {
  background: white;
  padding: 24px;
  border-radius: 10px;
  border: 1px solid #e5eaf2;
}

.stat-card p {
  color: #718096;
  margin-top: 0;
}

.stat-card h2 {
  color: #3157a4;
  font-size: 28px;
}

.stat-card span {
  color: #8a96a8;
  font-size: 13px;
}

.content-card h2 {
  color: #17243b;
}

.content-card > p {
  color: #718096;
}

.quick-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  margin-top: 25px;
}

.action-card {
  background: #f5f7fb;
  padding: 20px;
  border-radius: 8px;
}

.action-card h3 {
  color: #3157a4;
}

.action-card p {
  color: #718096;
  font-size: 14px;
}

@media (max-width: 750px) {
  .stats,
  .quick-actions {
    grid-template-columns: 1fr;
  }

  .header {
    align-items: flex-start;
    gap: 15px;
    flex-direction: column;
  }
}
</style>
