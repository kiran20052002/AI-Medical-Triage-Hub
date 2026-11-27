import React, { useEffect, useState } from 'react';
import api from '../services/api';

const AdminDashboard = () => {
  const [data, setData] = useState({
    total_patients: 0,
    total_doctors: 0,
    total_tickets: 0,
    all_users: [],
    reports: []
  });
  const [activeTab, setActiveTab] = useState('users');
  const [search, setSearch] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isUploading, setIsUploading] = useState(false);
  const [knowledgeBase, setKnowledgeBase] = useState([]);
  const [isKbLoading, setIsKbLoading] = useState(true);
  const [expandedDoc, setExpandedDoc] = useState(null);
  const [docChunks, setDocChunks] = useState(null);
  const [deletingFilename, setDeletingFilename] = useState(null);
  const [newDoctor, setNewDoctor] = useState({ email: '', password: '', specialist: '' });
  const [doctorError, setDoctorError] = useState('');
  const [isCreatingDoctor, setIsCreatingDoctor] = useState(false);
  const [removingDoctorId, setRemovingDoctorId] = useState(null);

  useEffect(() => {
    fetchData();
    fetchKnowledgeBase();
  }, []);

  const fetchData = async () => {
    try {
      const response = await api.get('/admin/dashboard');
      setData(response.data);
    } catch (err) {
      console.error('Failed to load admin data');
    } finally {
      setIsLoading(false);
    }
  };

  const fetchKnowledgeBase = async () => {
    try {
      setIsKbLoading(true);
      const response = await api.get('/admin/knowledge-base');
      setKnowledgeBase(response.data.documents || []);
    } catch (err) {
      console.error('Failed to load knowledge base');
    } finally {
      setIsKbLoading(false);
    }
  };

  const handleFileUpload = async (event) => {
    const file = event.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    try {
      setIsUploading(true);
      await api.post('/admin/upload-medical-pdf', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      alert('PDF uploaded and processed successfully.');
      fetchKnowledgeBase();
    } catch (err) {
      console.error(err);
      alert('Failed to upload PDF.');
    } finally {
      setIsUploading(false);
      event.target.value = null; // Reset input
    }
  };

  const toggleDocExpand = async (filename) => {
    if (expandedDoc === filename) {
      setExpandedDoc(null);
      setDocChunks(null);
      return;
    }
    setExpandedDoc(filename);
    setDocChunks(null);
    try {
      const response = await api.get(`/admin/knowledge-base/${encodeURIComponent(filename)}`);
      setDocChunks(response.data.chunks || []);
    } catch (err) {
      console.error('Failed to load document chunks');
      setDocChunks([]);
    }
  };

  const handleDeleteDocument = async (filename) => {
    if (!window.confirm(`Delete "${filename}" from the knowledge base? This removes all its chunks and embeddings.`)) {
      return;
    }
    try {
      setDeletingFilename(filename);
      await api.delete(`/admin/knowledge-base/${encodeURIComponent(filename)}`);
      if (expandedDoc === filename) {
        setExpandedDoc(null);
        setDocChunks(null);
      }
      fetchKnowledgeBase();
    } catch (err) {
      console.error(err);
      alert('Failed to delete document.');
    } finally {
      setDeletingFilename(null);
    }
  };

  const handleCreateDoctor = async (e) => {
    e.preventDefault();
    setDoctorError('');
    const formData = new FormData();
    formData.append('email', newDoctor.email);
    formData.append('password', newDoctor.password);
    formData.append('specialist', newDoctor.specialist);
    try {
      setIsCreatingDoctor(true);
      await api.post('/admin/doctors', formData, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
      });
      setNewDoctor({ email: '', password: '', specialist: '' });
      fetchData();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setDoctorError(typeof detail === 'string' ? detail : 'Failed to create doctor account.');
    } finally {
      setIsCreatingDoctor(false);
    }
  };

  const handleRemoveDoctor = async (user) => {
    if (!window.confirm(`Remove Dr. ${user.email}? Their open tickets will go back to the queue.`)) {
      return;
    }
    try {
      setRemovingDoctorId(user.id);
      await api.delete(`/admin/doctors/${user.id}`);
      fetchData();
    } catch (err) {
      console.error(err);
      alert('Failed to remove doctor.');
    } finally {
      setRemovingDoctorId(null);
    }
  };

  const filteredUsers = data.all_users.filter(u => 
    u.email.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="min-h-screen pb-20">
      <div className="max-w-6xl mx-auto pt-8 px-4">
        <div className="flex flex-wrap justify-between items-end gap-4 mb-10">
          <div>
            <div className="eyebrow mb-6"><span className="eyebrow-tag">Admin</span><span>Management console</span></div>
            <h2 className="page-title">System <span className="accent">Oversight</span></h2>
          </div>
          <div>
            <label className={`btn btn-primary ${isUploading ? 'loading' : ''}`}>
              {isUploading ? 'Uploading...' : 'Upload Medical PDF'}
              <input type="file" accept=".pdf" className="hidden" onChange={handleFileUpload} disabled={isUploading} />
            </label>
          </div>
        </div>
        
        {/* Stats Section */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-10">
          <div className="card bg-base-100/50 border border-white/5">
            <div className="card-body p-6">
                <div className="text-[10px] font-black uppercase tracking-[0.2em] text-gray-500 mb-2">Total Patients</div>
                <div className="text-4xl font-bold text-primary">{data.total_patients}</div>
            </div>
          </div>
          <div className="card bg-base-100/50 border border-white/5">
            <div className="card-body p-6">
                <div className="text-[10px] font-black uppercase tracking-[0.2em] text-gray-500 mb-2">Total Doctors</div>
                <div className="text-4xl font-bold text-primary">{data.total_doctors}</div>
            </div>
          </div>
          <div className="card bg-base-100/50 border border-white/5">
            <div className="card-body p-6">
                <div className="text-[10px] font-black uppercase tracking-[0.2em] text-gray-500 mb-2">Total Tickets</div>
                <div className="text-4xl font-bold text-white">{data.total_tickets}</div>
            </div>
          </div>
        </div>

        {/* Tabs Section */}
        <div role="tablist" className="tabs tabs-boxed mb-8 bg-base-300/50 border border-white/5 p-1.5 inline-flex">
          <button 
            role="tab" 
            className={`tab font-bold transition-all px-8 ${activeTab === 'users' ? 'tab-active !bg-primary !text-white rounded-lg' : 'text-gray-500 hover:text-gray-300'}`}
            onClick={() => setActiveTab('users')}
          >
            Manage Staff
          </button>
          <button 
            role="tab" 
            className={`tab font-bold transition-all px-8 ${activeTab === 'reports' ? 'tab-active !bg-primary !text-white rounded-lg' : 'text-gray-500 hover:text-gray-300'}`}
            onClick={() => setActiveTab('reports')}
          >
            Medical Reports
          </button>
          <button
            role="tab"
            className={`tab font-bold transition-all px-8 ${activeTab === 'knowledge' ? 'tab-active !bg-primary !text-white rounded-lg' : 'text-gray-500 hover:text-gray-300'}`}
            onClick={() => setActiveTab('knowledge')}
          >
            Knowledge Base
          </button>
        </div>

        {activeTab === 'users' && (
          <div className="">
            <form onSubmit={handleCreateDoctor} className="bg-base-100/30 rounded-2xl border border-white/5 p-6 mb-8">
              <div className="text-[10px] font-black uppercase tracking-[0.2em] text-gray-500 mb-4">Add Doctor Account</div>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <input
                  type="email"
                  required
                  value={newDoctor.email}
                  onChange={(e) => setNewDoctor({ ...newDoctor, email: e.target.value })}
                  placeholder="doctor@hospital.com"
                  className="input input-bordered w-full bg-base-100 border-white/10 focus:border-primary rounded-xl"
                />
                <input
                  type="password"
                  required
                  minLength={8}
                  value={newDoctor.password}
                  onChange={(e) => setNewDoctor({ ...newDoctor, password: e.target.value })}
                  placeholder="Temporary password"
                  className="input input-bordered w-full bg-base-100 border-white/10 focus:border-primary rounded-xl"
                />
                <input
                  type="text"
                  required
                  value={newDoctor.specialist}
                  onChange={(e) => setNewDoctor({ ...newDoctor, specialist: e.target.value })}
                  placeholder="e.g. Cardiology, Dermatology"
                  className="input input-bordered w-full bg-base-100 border-white/10 focus:border-primary rounded-xl"
                />
                <button type="submit" disabled={isCreatingDoctor} className="btn btn-primary rounded-xl">
                  {isCreatingDoctor ? 'Creating...' : 'Add Doctor'}
                </button>
              </div>
              {doctorError && <p className="text-red-300 text-xs font-bold mt-3">{doctorError}</p>}
            </form>

            <div className="relative mb-8 max-w-md">
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search database..."
                className="input input-bordered w-full bg-base-100 border-white/10 focus:border-primary transition-all rounded-xl h-12"
              />
            </div>

            <div className="overflow-x-auto bg-base-100/30 rounded-2xl border border-white/5">
              <table className="table w-full">
                <thead>
                  <tr className="text-gray-500 uppercase text-[10px] tracking-widest border-b border-white/5">
                    <th className="px-8 py-5">Email Address</th>
                    <th className="px-8 py-5">Assigned Role</th>
                    <th className="px-8 py-5">Clinical Specialization</th>
                    <th className="px-8 py-5"></th>
                  </tr>
                </thead>
                <tbody className="text-gray-300">
                  {filteredUsers.map((user) => (
                    <tr key={user.id} className="border-b border-white/[0.03] hover:bg-white/[0.02] transition-colors">
                      <td className="px-8 py-5 font-medium text-white">{user.email}</td>
                      <td className="px-8 py-5">
                        <span className={`badge badge-sm font-black uppercase tracking-widest py-3 px-3 h-auto ${user.role === 'doctor' ? 'badge-primary' : 'badge-ghost border-white/10'}`}>
                          {user.role}
                        </span>
                      </td>
                      <td className="px-8 py-5 text-[10px] font-bold uppercase tracking-widest text-gray-500">
                        {user.specialist ? user.specialist.join(', ') : <span className="opacity-30">N/A</span>}
                      </td>
                      <td className="px-8 py-5 text-right">
                        <button
                          className="btn btn-xs btn-error btn-outline"
                          onClick={() => handleRemoveDoctor(user)}
                          disabled={removingDoctorId === user.id}
                        >
                          {removingDoctorId === user.id ? 'Removing...' : 'Remove'}
                        </button>
                      </td>
                    </tr>
                  ))}
                  {filteredUsers.length === 0 && (
                    <tr>
                      <td colSpan="4" className="text-center py-16 text-gray-500 uppercase text-[10px] font-black tracking-[0.3em] italic">No records found</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {activeTab === 'reports' && (
          <div className="space-y-6 max-w-4xl">
            {data.reports.length === 0 ? (
              <div className="bg-base-100/30 p-20 text-center rounded-3xl border border-white/5">
                 <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth="1" stroke="gray" className="w-16 h-16 mx-auto mb-4 opacity-20">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
                </svg>
                <p className="text-gray-500 font-black uppercase text-[10px] tracking-[0.3em]">No medical records found</p>
              </div>
            ) : (
              data.reports.map((report, idx) => (
                <div key={idx} className="collapse collapse-arrow bg-base-100/50 border border-white/5 rounded-2xl overflow-hidden">
                  <input type="checkbox" /> 
                  <div className="collapse-title text-lg font-bold text-white flex justify-between items-center py-6 px-8">
                    <span>Clinical Report #{data.reports.length - idx}</span>
                    <span className="text-[10px] text-gray-500 font-black uppercase tracking-widest">{new Date(report.createdAt || report.created_at).toLocaleDateString()}</span>
                  </div>
                  <div className="collapse-content border-t border-white/5 p-8 bg-base-200/30">
                    <div className="prose prose-sm max-w-none text-gray-400">
                      <div className="flex items-center gap-2 mb-4">
                           <span className="w-2 h-2 rounded-full bg-primary"></span>
                           <h4 className="text-primary font-bold uppercase text-[10px] tracking-widest my-0">Medical Diagnostic Plan</h4>
                      </div>
                      <p className="leading-relaxed whitespace-pre-wrap text-gray-300 font-medium">{report.content?.plan}</p>
                      
                      <div className="mt-10 pt-6 border-t border-white/5 grid grid-cols-2 gap-4">
                        <div className="flex flex-col gap-1">
                            <span className="text-[8px] uppercase font-black text-gray-600 tracking-widest">Ticket Correlation</span>
                            <span className="text-[10px] font-mono text-gray-400">{report.ticket_id}</span>
                        </div>
                        <div className="flex flex-col gap-1">
                            <span className="text-[8px] uppercase font-black text-gray-600 tracking-widest">Authenticated Clinician</span>
                            <span className="text-[10px] font-mono text-gray-400">{report.content?.doctor_id}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'knowledge' && (
          <div className="space-y-6 max-w-4xl">
            {isKbLoading ? (
              <div className="text-center py-16 text-gray-500 uppercase text-[10px] font-black tracking-[0.3em]">Loading...</div>
            ) : knowledgeBase.length === 0 ? (
              <div className="bg-base-100/30 p-20 text-center rounded-3xl border border-white/5">
                <p className="text-gray-500 font-black uppercase text-[10px] tracking-[0.3em]">No documents ingested yet</p>
              </div>
            ) : (
              knowledgeBase.map((doc) => (
                <div key={doc.filename} className="collapse collapse-arrow bg-base-100/50 border border-white/5 rounded-2xl overflow-hidden">
                  <input
                    type="checkbox"
                    checked={expandedDoc === doc.filename}
                    onChange={() => toggleDocExpand(doc.filename)}
                  />
                  <div className="collapse-title text-lg font-bold text-white flex justify-between items-center py-6 px-8 pr-16">
                    <div className="flex flex-col gap-1">
                      <span>{doc.filename}</span>
                      <span className="text-[10px] text-gray-500 font-black uppercase tracking-widest">
                        {doc.chunk_count} chunk{doc.chunk_count === 1 ? '' : 's'} · Uploaded {new Date(doc.uploaded_at).toLocaleDateString()}
                      </span>
                    </div>
                    <button
                      className={`btn btn-sm btn-error btn-outline ${deletingFilename === doc.filename ? 'loading' : ''}`}
                      onClick={(e) => { e.preventDefault(); e.stopPropagation(); handleDeleteDocument(doc.filename); }}
                      disabled={deletingFilename === doc.filename}
                    >
                      {deletingFilename === doc.filename ? '' : 'Delete'}
                    </button>
                  </div>
                  <div className="collapse-content border-t border-white/5 p-8 bg-base-200/30">
                    {docChunks === null ? (
                      <p className="text-gray-500 text-sm">Loading chunks...</p>
                    ) : (
                      <div className="space-y-4">
                        {docChunks.map((chunk) => (
                          <div key={chunk.id} className="bg-base-100/40 rounded-xl p-4 border border-white/5">
                            <div className="text-[10px] font-black uppercase tracking-widest text-primary mb-2">{chunk.title}</div>
                            <p className="text-gray-400 text-sm whitespace-pre-wrap leading-relaxed">{chunk.content}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default AdminDashboard;
